"""Recoverable checkpoint creation and conflict-aware byte-level rollback."""
from __future__ import annotations

from pathlib import Path
from typing import Any

from src.agent.patcher import apply_content_safely, sha256_text
from src.agent.store import AgentStore
from src.workspace.path_guard import resolve_safe_path


def rollback_checkpoint(
    store: AgentStore,
    workspace_root: Path,
    checkpoint_id: int,
) -> dict[str, Any]:
    cp = store.get_checkpoint(checkpoint_id)
    if cp is None:
        raise KeyError(f"Checkpoint {checkpoint_id} not found.")
    if cp["status"] != "active":
        raise ValueError(f"Checkpoint {checkpoint_id} is already '{cp['status']}'.")

    rel_path = cp["rel_path"]
    target = resolve_safe_path(workspace_root, rel_path)

    # Conflict detection: reject rollback if file was modified after patch application
    expected_post_sha = cp.get("post_sha256")
    if expected_post_sha is not None:
        if not target.is_file():
            raise ValueError(
                f"Rollback conflict: '{rel_path}' was deleted or moved after patch application."
            )
        current_content = target.read_text(encoding="utf-8", errors="replace")
        current_sha = sha256_text(current_content)
        if current_sha != expected_post_sha:
            raise ValueError(
                f"Rollback conflict: '{rel_path}' was modified after patch application. "
                "Refusing to overwrite newer changes."
            )

    if cp["existed"]:
        original = cp["original_content"] or ""
        apply_content_safely(workspace_root, rel_path, original)
        restored_sha = sha256_text(original)
    else:
        if target.exists():
            target.unlink()
        restored_sha = None

    store.mark_checkpoint_rolled_back(checkpoint_id)
    store.update_patch_status(cp["patch_id"], "rolled_back")
    return {
        "checkpoint_id": checkpoint_id,
        "patch_id": cp["patch_id"],
        "rel_path": rel_path,
        "restored_sha256": restored_sha,
        "status": "rolled_back",
    }
