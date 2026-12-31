"""SQLite + FTS5 persistence for repository intelligence (stdlib only)."""
from __future__ import annotations

import logging
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

logger = logging.getLogger(__name__)

DEFAULT_DB_PATH = Path(".assistant_data") / "assistant.db"
SCHEMA_VERSION = 2


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class IndexDB:
    """Lightweight SQLite + FTS5 store optimized for low-RAM Windows hosts."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()
        self._harden_permissions()

    def _harden_permissions(self) -> None:
        """Restrict DB file permissions to owner where supported (POSIX)."""
        if os.name == "nt":
            return
        try:
            if self.db_path.exists():
                os.chmod(self.db_path, 0o600)
        except OSError as err:
            logger.debug("Could not tighten permissions on %s: %s", self.db_path, err)

    def integrity_check(self) -> tuple[bool, str]:
        """Run SQLite PRAGMA integrity_check and return (is_ok, detail)."""
        with self.connect() as conn:
            row = conn.execute("PRAGMA integrity_check;").fetchone()
            detail = str(row[0]) if row else "unknown"
            return detail.lower() == "ok", detail

    def backup_to(self, backup_path: str | Path) -> Path:
        """Create a consistent SQLite backup using the online backup API."""
        dest = Path(backup_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as src:
            dst = sqlite3.connect(str(dest))
            try:
                src.backup(dst)
            finally:
                dst.close()
        return dest

    def get_schema_version(self) -> int:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT MAX(version) AS v FROM schema_migrations"
            ).fetchone()
            return int(row["v"]) if row and row["v"] is not None else 0

    def revoke_token_digest(self, token_digest: str) -> None:
        """Persist a revoked token SHA-256 digest across restarts."""
        with self.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO revoked_tokens (token_digest, revoked_at) VALUES (?, ?)",
                (token_digest, _utc_now()),
            )

    def is_token_digest_revoked(self, token_digest: str) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM revoked_tokens WHERE token_digest = ?",
                (token_digest,),
            ).fetchone()
            return row is not None

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout = 15000;")
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS revoked_tokens (
                    token_digest TEXT PRIMARY KEY,
                    revoked_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS workspaces (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    root_path TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    last_indexed_at TEXT
                );

                CREATE TABLE IF NOT EXISTS files (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id INTEGER NOT NULL,
                    rel_path TEXT NOT NULL,
                    language TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    mtime REAL NOT NULL,
                    UNIQUE(workspace_id, rel_path),
                    FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS symbols (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_id INTEGER NOT NULL,
                    workspace_id INTEGER NOT NULL,
                    rel_path TEXT NOT NULL,
                    name TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    start_line INTEGER NOT NULL,
                    end_line INTEGER NOT NULL,
                    signature TEXT NOT NULL,
                    docstring TEXT NOT NULL,
                    FOREIGN KEY(file_id) REFERENCES files(id) ON DELETE CASCADE,
                    FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS dependencies (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    workspace_id INTEGER NOT NULL,
                    src_file TEXT NOT NULL,
                    target TEXT NOT NULL,
                    kind TEXT NOT NULL,
                    FOREIGN KEY(workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE
                );

                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    workspace_id UNINDEXED,
                    file_id UNINDEXED,
                    rel_path,
                    start_line UNINDEXED,
                    end_line UNINDEXED,
                    content
                );

                CREATE INDEX IF NOT EXISTS idx_files_ws ON files(workspace_id);
                CREATE INDEX IF NOT EXISTS idx_symbols_ws_path ON symbols(workspace_id, rel_path);
                CREATE INDEX IF NOT EXISTS idx_deps_ws ON dependencies(workspace_id);
                """
            )
            conn.execute(
                "INSERT OR IGNORE INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                (SCHEMA_VERSION, _utc_now()),
            )

    # ------------------------------------------------------------------
    # Workspace CRUD
    # ------------------------------------------------------------------
    def upsert_workspace(self, name: str, root_path: str) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM workspaces WHERE root_path = ?", (root_path,)
            ).fetchone()
            if row is not None:
                conn.execute(
                    "UPDATE workspaces SET name = ? WHERE id = ?",
                    (name, row["id"]),
                )
                return dict(
                    conn.execute(
                        "SELECT * FROM workspaces WHERE id = ?", (row["id"],)
                    ).fetchone()
                )
            now = _utc_now()
            cur = conn.execute(
                "INSERT INTO workspaces (name, root_path, created_at) VALUES (?, ?, ?)",
                (name, root_path, now),
            )
            return dict(
                conn.execute(
                    "SELECT * FROM workspaces WHERE id = ?", (cur.lastrowid,)
                ).fetchone()
            )

    def list_workspaces(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM workspaces ORDER BY id DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_workspace(self, workspace_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM workspaces WHERE id = ?", (workspace_id,)
            ).fetchone()
            return dict(row) if row is not None else None

    def delete_workspace(self, workspace_id: int) -> bool:
        with self.connect() as conn:
            conn.execute(
                "DELETE FROM chunks_fts WHERE workspace_id = ?", (str(workspace_id),)
            )
            cur = conn.execute(
                "DELETE FROM workspaces WHERE id = ?", (workspace_id,)
            )
            return cur.rowcount > 0

    def mark_indexed(self, workspace_id: int) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE workspaces SET last_indexed_at = ? WHERE id = ?",
                (_utc_now(), workspace_id),
            )

    def list_symbols(
        self, workspace_id: int, rel_path: str | None = None
    ) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if rel_path:
                rows = conn.execute(
                    "SELECT rel_path, name, kind, start_line, end_line, signature, docstring "
                    "FROM symbols WHERE workspace_id = ? AND rel_path = ? ORDER BY start_line",
                    (workspace_id, rel_path),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT rel_path, name, kind, start_line, end_line, signature, docstring "
                    "FROM symbols WHERE workspace_id = ? ORDER BY rel_path, start_line",
                    (workspace_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def list_dependencies(self, workspace_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT src_file, target, kind FROM dependencies WHERE workspace_id = ? ORDER BY src_file, target",
                (workspace_id,),
            ).fetchall()
            return [dict(r) for r in rows]
