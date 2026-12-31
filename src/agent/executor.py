"""Orchestrates safe diff-first agent tasks: plan -> propose -> approve -> apply -> rollback."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agent.history import rollback_checkpoint
from src.agent.impact import analyze_change_impact
from src.agent.patcher import (
    MAX_PATCH_CONTENT_BYTES,
    apply_content_safely,
    build_unified_diff,
    read_target_snapshot,
    sha256_text,
)
from src.agent.planner import build_bounded_plan
from src.agent.store import AgentStore
from src.agent.test_runner import run_selected_tests
from src.indexing.db import IndexDB
from src.indexing.retriever import RepositoryRetriever
from src.models.router import ModelRouter

MAX_RETRIES = 2


class AgentExecutor:
    """Executes bounded, approval-gated coding agent workflows."""

    def __init__(
        self,
        db: IndexDB | None = None,
        router: ModelRouter | None = None,
    ):
        self.db = db or IndexDB()
        self.store = AgentStore(self.db)
        self.store.recover_stuck_applying_patches()
        self.retriever = RepositoryRetriever(self.db)
        self.router = router or ModelRouter()

    def _get_workspace_root(self, workspace_id: int) -> Path:
        ws = self.db.get_workspace(workspace_id)
        if ws is None:
            raise KeyError(f"Workspace {workspace_id} not found.")
        return Path(ws["root_path"]).resolve()

    def create_task(
        self,
        workspace_id: int,
        request_text: str,
        *,
        mode: str = "auto",
        proposed_edits: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Plan a task and stage optional diff proposals WITHOUT modifying any files."""
        if not request_text or not request_text.strip():
            raise ValueError("Task request text is required.")

        root = self._get_workspace_root(workspace_id)
        ctx = self.retriever.build_context(workspace_id, request_text)
        plan = build_bounded_plan(
            request_text,
            ctx["context"],
            ctx["citations"],
            router=self.router,
            mode=mode,
        )

        status = "pending_approval" if proposed_edits else "planned"
        task = self.store.create_task(
            workspace_id=workspace_id,
            request_text=request_text.strip(),
            mode=mode,
            status=status,
            plan=plan,
            citations=ctx["citations"],
        )

        if proposed_edits:
            for edit in proposed_edits[:6]:
                rel_path = edit.get("rel_path", "")
                new_content = edit.get("proposed_content", "")
                if not isinstance(new_content, str):
                    raise ValueError("proposed_content must be a string.")
                if len(new_content.encode("utf-8")) > MAX_PATCH_CONTENT_BYTES:
                    raise ValueError(
                        f"Patch content exceeds maximum allowed size of {MAX_PATCH_CONTENT_BYTES // 1024} KB."
                    )
                rationale = edit.get("rationale", "Proposed edit.")
                _, _, old_content, old_sha = read_target_snapshot(root, rel_path)
                diff = build_unified_diff(rel_path, old_content, new_content)
                self.store.create_patch(
                    task_id=task["id"],
                    workspace_id=workspace_id,
                    rel_path=rel_path,
                    unified_diff=diff,
                    original_sha256=old_sha,
                    proposed_content=new_content,
                    rationale=rationale,
                )
            task = self.store.get_task(task["id"]) or task

        return task

    def get_task_impact(self, task_id: int) -> dict[str, Any] | None:
        task = self.store.get_task(task_id)
        if task is None:
            return None
        paths = [p["rel_path"] for p in task.get("patches", [])]
        if not paths:
            for c in task.get("citations", []):
                if ":" in c:
                    paths.append(c.split(":", 1)[0])
        deps = self.db.list_dependencies(task["workspace_id"])
        return {
            "task_id": task_id,
            "workspace_id": task["workspace_id"],
            **analyze_change_impact(paths, dependency_edges=deps),
        }

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        return self.store.get_task(task_id)

    def approve_patch(self, patch_id: int) -> dict[str, Any]:
        """Atomically verify hash integrity, create a checkpoint, and apply an approved patch."""
        patch = self.store.get_patch(patch_id)
        if patch is None:
            raise KeyError(f"Patch {patch_id} not found.")
        if patch["status"] != "pending_approval":
            raise ValueError(f"Patch {patch_id} is '{patch['status']}', not pending_approval.")

        # Atomic CAS claim prevents duplicate/concurrent approvals
        if not self.store.claim_patch_for_approval(patch_id):
            raise ValueError(f"Patch {patch_id} is already being processed or decided.")

        try:
            root = self._get_workspace_root(patch["workspace_id"])
            _, existed, old_content, old_sha = read_target_snapshot(root, patch["rel_path"])

            # Stale patch detection: file must match proposal snapshot exactly
            if old_sha != patch["original_sha256"]:
                self.store.update_patch_status(patch_id, "stale")
                raise ValueError(
                    f"Patch {patch_id} is stale: '{patch['rel_path']}' changed since proposal. "
                    "Please generate a new patch proposal."
                )

            post_sha = sha256_text(patch["proposed_content"])
            checkpoint = self.store.create_checkpoint(
                workspace_id=patch["workspace_id"],
                patch_id=patch_id,
                rel_path=patch["rel_path"],
                existed=existed,
                original_sha256=old_sha,
                post_sha256=post_sha,
                original_content=old_content if existed else None,
            )

            apply_content_safely(root, patch["rel_path"], patch["proposed_content"])
            self.store.update_patch_status(patch_id, "applied", checkpoint_id=checkpoint["id"])

            # Update task status accurately when multiple patches exist
            task = self.store.get_task(patch["task_id"])
            if task and all(p["status"] == "applied" for p in task.get("patches", [])):
                self.store.update_task_status(patch["task_id"], "applied")
            elif task:
                self.store.update_task_status(patch["task_id"], "partially_applied")

            return {
                "patch_id": patch_id,
                "checkpoint_id": checkpoint["id"],
                "rel_path": patch["rel_path"],
                "post_sha256": post_sha,
                "status": "applied",
            }
        except Exception:
            # Release claim back to pending_approval only if still 'applying'
            current = self.store.get_patch(patch_id)
            if current and current["status"] == "applying":
                self.store.update_patch_status(patch_id, "pending_approval")
            raise

    def reject_patch(self, patch_id: int) -> dict[str, Any]:
        patch = self.store.get_patch(patch_id)
        if patch is None:
            raise KeyError(f"Patch {patch_id} not found.")
        if patch["status"] != "pending_approval":
            raise ValueError(f"Patch {patch_id} is '{patch['status']}', not pending_approval.")

        self.store.update_patch_status(patch_id, "rejected")
        self.store.update_task_status(patch["task_id"], "rejected")
        return {"patch_id": patch_id, "status": "rejected"}

    def rollback(self, checkpoint_id: int) -> dict[str, Any]:
        cp = self.store.get_checkpoint(checkpoint_id)
        if cp is None:
            raise KeyError(f"Checkpoint {checkpoint_id} not found.")
        root = self._get_workspace_root(cp["workspace_id"])
        return rollback_checkpoint(self.store, root, checkpoint_id)

    def rollback_task(self, task_id: int) -> dict[str, Any]:
        """Roll back all active checkpoints created by a task in reverse order."""
        task = self.store.get_task(task_id)
        if task is None:
            raise KeyError(f"Task {task_id} not found.")
        root = self._get_workspace_root(task["workspace_id"])
        checkpoint_ids = [
            p["checkpoint_id"]
            for p in reversed(task.get("patches", []))
            if p.get("checkpoint_id") is not None and p.get("status") == "applied"
        ]
        results: list[dict[str, Any]] = []
        conflicts: list[dict[str, Any]] = []
        for cp_id in checkpoint_ids:
            try:
                results.append(rollback_checkpoint(self.store, root, cp_id))
            except ValueError as err:
                conflicts.append({"checkpoint_id": cp_id, "error": str(err)})
        if results and not conflicts:
            self.store.update_task_status(task_id, "rolled_back")
        return {
            "task_id": task_id,
            "rolled_back": results,
            "conflicts": conflicts,
            "status": "rolled_back" if (results and not conflicts) else "partial_conflict",
        }

    def list_history(self, workspace_id: int) -> list[dict[str, Any]]:
        self._get_workspace_root(workspace_id)
        return self.store.list_history(workspace_id)

    def verify_task(self, task_id: int, *, timeout: int = 30) -> dict[str, Any]:
        """Run impact-selected pytest files strictly inside the task workspace."""
        impact = self.get_task_impact(task_id)
        if impact is None:
            raise KeyError(f"Task {task_id} not found.")
        root = self._get_workspace_root(impact["workspace_id"])
        result = run_selected_tests(root, impact["tests_required"], timeout=timeout)
        return {
            "task_id": task_id,
            "workspace_id": impact["workspace_id"],
            **result,
        }
