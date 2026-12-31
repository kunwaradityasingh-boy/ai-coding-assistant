"""SQLite persistence for agent tasks, steps, patch proposals, and checkpoints."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from src.indexing.db import IndexDB


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentStore:
    """Stores agent lifecycle state inside the existing IndexDB SQLite file."""

    def __init__(self, db: IndexDB | None = None):
        self.db = db or IndexDB()
        self._init_schema()

    def _init_schema(self) -> None:
        with self.db.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS agent_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id INTEGER NOT NULL,
                    request TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    citations_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS patch_proposals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER NOT NULL,
                    workspace_id INTEGER NOT NULL,
                    rel_path TEXT NOT NULL,
                    unified_diff TEXT NOT NULL,
                    original_sha256 TEXT,
                    proposed_content TEXT NOT NULL,
                    rationale TEXT NOT NULL,
                    status TEXT NOT NULL,
                    checkpoint_id INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(task_id) REFERENCES agent_tasks(id) ON DELETE CASCADE,
                    FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS checkpoints (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id INTEGER NOT NULL,
                    patch_id INTEGER NOT NULL,
                    rel_path TEXT NOT NULL,
                    existed INTEGER NOT NULL,
                    original_sha256 TEXT,
                    post_sha256 TEXT,
                    original_content TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE,
                    FOREIGN KEY(patch_id) REFERENCES patch_proposals(id) ON DELETE CASCADE
                );
                """
            )
            # Safe additive migration for existing databases missing post_sha256
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(checkpoints)").fetchall()
            }
            if "post_sha256" not in cols:
                conn.execute("ALTER TABLE checkpoints ADD COLUMN post_sha256 TEXT")

    def create_task(
        self,
        workspace_id: int,
        request_text: str,
        mode: str,
        status: str,
        plan: list[dict[str, Any]],
        citations: list[str],
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO agent_tasks "
                "(workspace_id, request, mode, status, plan_json, citations_json, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    workspace_id,
                    request_text,
                    mode,
                    status,
                    json.dumps(plan),
                    json.dumps(citations),
                    now,
                    now,
                ),
            )
            task_id = cur.lastrowid
        return self.get_task(task_id) or {}

    def get_task(self, task_id: int) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM agent_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            if row is None:
                return None
            patches = conn.execute(
                "SELECT id, rel_path, unified_diff, original_sha256, rationale, status, checkpoint_id, created_at, updated_at "
                "FROM patch_proposals WHERE task_id = ? ORDER BY id",
                (task_id,),
            ).fetchall()
        data = dict(row)
        data["plan"] = json.loads(data.pop("plan_json"))
        data["citations"] = json.loads(data.pop("citations_json"))
        data["patches"] = [dict(p) for p in patches]
        return data

    def update_task_status(self, task_id: int, status: str) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE agent_tasks SET status = ?, updated_at = ? WHERE id = ?",
                (status, _utc_now(), task_id),
            )

    def create_patch(
        self,
        *,
        task_id: int,
        workspace_id: int,
        rel_path: str,
        unified_diff: str,
        original_sha256: str | None,
        proposed_content: str,
        rationale: str,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO patch_proposals "
                "(task_id, workspace_id, rel_path, unified_diff, original_sha256, proposed_content, rationale, status, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending_approval', ?, ?)",
                (
                    task_id,
                    workspace_id,
                    rel_path,
                    unified_diff,
                    original_sha256,
                    proposed_content,
                    rationale,
                    now,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM patch_proposals WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return dict(row)

    def get_patch(self, patch_id: int) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM patch_proposals WHERE id = ?", (patch_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def update_patch_status(
        self,
        patch_id: int,
        status: str,
        *,
        checkpoint_id: int | None = None,
    ) -> None:
        with self.db.connect() as conn:
            if checkpoint_id is not None:
                conn.execute(
                    "UPDATE patch_proposals SET status = ?, checkpoint_id = ?, updated_at = ? WHERE id = ?",
                    (status, checkpoint_id, _utc_now(), patch_id),
                )
            else:
                conn.execute(
                    "UPDATE patch_proposals SET status = ?, updated_at = ? WHERE id = ?",
                    (status, _utc_now(), patch_id),
                )

    def claim_patch_for_approval(self, patch_id: int) -> bool:
        """Atomically transition patch from pending_approval -> applying (CAS)."""
        with self.db.connect() as conn:
            cur = conn.execute(
                "UPDATE patch_proposals SET status = 'applying', updated_at = ? "
                "WHERE id = ? AND status = 'pending_approval'",
                (_utc_now(), patch_id),
            )
            return cur.rowcount == 1

    def recover_stuck_applying_patches(self) -> int:
        """Reset any patch left in 'applying' after an interrupted process restart."""
        with self.db.connect() as conn:
            cur = conn.execute(
                "UPDATE patch_proposals SET status = 'pending_approval', updated_at = ? "
                "WHERE status = 'applying'",
                (_utc_now(),),
            )
            return int(cur.rowcount or 0)

    def create_checkpoint(
        self,
        *,
        workspace_id: int,
        patch_id: int,
        rel_path: str,
        existed: bool,
        original_sha256: str | None,
        post_sha256: str | None,
        original_content: str | None,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.db.connect() as conn:
            cur = conn.execute(
                "INSERT INTO checkpoints "
                "(workspace_id, patch_id, rel_path, existed, original_sha256, post_sha256, original_content, status, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'active', ?)",
                (
                    workspace_id,
                    patch_id,
                    rel_path,
                    1 if existed else 0,
                    original_sha256,
                    post_sha256,
                    original_content,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM checkpoints WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
        return dict(row)

    def get_checkpoint(self, checkpoint_id: int) -> dict[str, Any] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM checkpoints WHERE id = ?", (checkpoint_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def mark_checkpoint_rolled_back(self, checkpoint_id: int) -> None:
        with self.db.connect() as conn:
            conn.execute(
                "UPDATE checkpoints SET status = 'rolled_back' WHERE id = ?",
                (checkpoint_id,),
            )

    def list_history(self, workspace_id: int, limit: int = 50) -> list[dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 200))
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT id, patch_id, rel_path, existed, original_sha256, post_sha256, status, created_at "
                "FROM checkpoints WHERE workspace_id = ? ORDER BY id DESC LIMIT ?",
                (workspace_id, safe_limit),
            ).fetchall()
        return [dict(r) for r in rows]
