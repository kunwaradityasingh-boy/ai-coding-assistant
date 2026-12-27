"""Orchestrates safe diff-first agent tasks: plan -> propose -> approve -> apply -> rollback."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agent.history import rollback_checkpoint
from src.agent.patcher import (
    apply_content_safely,
    build_unified_diff,
    read_target_snapshot,
)
from src.agent.planner import build_bounded_plan
from src.agent.store import AgentStore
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

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        return self.store.get_task(task_id)

    def approve_patch(self, patch_id: int) -> dict[str, Any]:
        """Create a recoverable checkpoint and apply a single approved patch."""
        patch = self.store.get_patch(patch_id)
        if patch is None:
            raise KeyError(f"Patch {patch_id} not found.")
        if patch["status"] != "pending_approval":
            raise ValueError(f"Patch {patch_id} is '{patch['status']}', not pending_approval.")

        root = self._get_workspace_root(patch["workspace_id"])
        _, existed, old_content, old_sha = read_target_snapshot(root, patch["rel_path"])

        checkpoint = self.store.create_checkpoint(
            workspace_id=patch["workspace_id"],
            patch_id=patch_id,
            rel_path=patch["rel_path"],
            existed=existed,
            original_sha256=old_sha,
            original_content=old_content if existed else None,
        )

        apply_content_safely(root, patch["rel_path"], patch["proposed_content"])
        self.store.update_patch_status(patch_id, "applied", checkpoint_id=checkpoint["id"])
        self.store.update_task_status(patch["task_id"], "applied")

        return {
            "patch_id": patch_id,
            "checkpoint_id": checkpoint["id"],
            "rel_path": patch["rel_path"],
            "status": "applied",
        }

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

    def list_history(self, workspace_id: int) -> list[dict[str, Any]]:
        self._get_workspace_root(workspace_id)
        return self.store.list_history(workspace_id)
