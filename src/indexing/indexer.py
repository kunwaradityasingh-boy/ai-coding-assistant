"""Incremental SHA-256 repository indexer using SQLite + FTS5."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from src.indexing.db import IndexDB
from src.indexing.symbols import extract_symbols_and_deps
from src.workspace.ignore import is_ignored_rel_path, load_gitignore_patterns
from src.workspace.path_guard import detect_language, is_allowed_index_file

CHUNK_LINES = 80
CHUNK_OVERLAP = 15


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def chunk_text_with_lines(
    content: str,
    *,
    chunk_lines: int = CHUNK_LINES,
    overlap: int = CHUNK_OVERLAP,
) -> list[tuple[int, int, str]]:
    """Split text into overlapping line chunks with 1-based start/end lines."""
    lines = content.splitlines()
    if not lines:
        return []
    chunks: list[tuple[int, int, str]] = []
    step = max(1, chunk_lines - overlap)
    idx = 0
    total = len(lines)
    while idx < total:
        end_idx = min(total, idx + chunk_lines)
        snippet = "\n".join(lines[idx:end_idx])
        chunks.append((idx + 1, end_idx, snippet))
        if end_idx >= total:
            break
        idx += step
    return chunks


class RepositoryIndexer:
    """Incrementally indexes a registered workspace without executing its code."""

    def __init__(self, db: IndexDB | None = None):
        self.db = db or IndexDB()

    def index_workspace(self, workspace_id: int) -> dict[str, Any]:
        ws = self.db.get_workspace(workspace_id)
        if ws is None:
            raise KeyError(f"Workspace {workspace_id} not found.")
        root = Path(ws["root_path"]).resolve()
        if not root.is_dir():
            raise FileNotFoundError(f"Workspace root missing: {root}")

        gitignore = load_gitignore_patterns(root)
        discovered: dict[str, Path] = {}
        excluded_counts: dict[str, int] = {}

        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            current = Path(dirpath)
            rel_dir = current.relative_to(root).as_posix()
            if rel_dir == ".":
                rel_dir = ""

            kept_dirs: list[str] = []
            for dname in sorted(dirnames):
                dpath = current / dname
                drel = f"{rel_dir}/{dname}".lstrip("/")
                if is_ignored_rel_path(drel, is_dir=True, extra_patterns=gitignore):
                    continue
                if os.path.islink(dpath):
                    excluded_counts["symlink_dir"] = excluded_counts.get("symlink_dir", 0) + 1
                    continue
                kept_dirs.append(dname)
            dirnames[:] = kept_dirs

            for fname in sorted(filenames):
                fpath = current / fname
                frel = f"{rel_dir}/{fname}".lstrip("/")
                if is_ignored_rel_path(frel, is_dir=False, extra_patterns=gitignore):
                    continue
                allowed, reason = is_allowed_index_file(root, fpath)
                if not allowed:
                    excluded_counts[reason] = excluded_counts.get(reason, 0) + 1
                    continue
                discovered[frel] = fpath

        stats = {
            "workspace_id": workspace_id,
            "indexed": 0,
            "updated": 0,
            "skipped": 0,
            "removed": 0,
            "symbols": 0,
            "dependencies": 0,
            "excluded": excluded_counts,
        }

        with self.db.connect() as conn:
            existing_rows = conn.execute(
                "SELECT id, rel_path, sha256 FROM files WHERE workspace_id = ?",
                (workspace_id,),
            ).fetchall()
            existing = {r["rel_path"]: (r["id"], r["sha256"]) for r in existing_rows}

            # Remove deleted files
            for rel_path, (file_id, _) in list(existing.items()):
                if rel_path not in discovered:
                    conn.execute("DELETE FROM chunks_fts WHERE file_id = ?", (str(file_id),))
                    conn.execute("DELETE FROM files WHERE id = ?", (file_id,))
                    stats["removed"] += 1

            # Process discovered files incrementally by SHA-256
            for rel_path, fpath in discovered.items():
                try:
                    raw = fpath.read_bytes()
                    stat = fpath.stat()
                except OSError:
                    excluded_counts["read_error"] = excluded_counts.get("read_error", 0) + 1
                    continue

                digest = _sha256_bytes(raw)
                prev = existing.get(rel_path)
                if prev is not None and prev[1] == digest:
                    stats["skipped"] += 1
                    continue

                content = raw.decode("utf-8", errors="replace")
                language = detect_language(fpath)
                symbols, deps = extract_symbols_and_deps(content, language)
                chunks = chunk_text_with_lines(content)

                if prev is not None:
                    file_id = prev[0]
                    conn.execute("DELETE FROM symbols WHERE file_id = ?", (file_id,))
                    conn.execute(
                        "DELETE FROM dependencies WHERE workspace_id = ? AND src_file = ?",
                        (workspace_id, rel_path),
                    )
                    conn.execute("DELETE FROM chunks_fts WHERE file_id = ?", (str(file_id),))
                    conn.execute(
                        "UPDATE files SET language=?, sha256=?, size_bytes=?, mtime=? WHERE id=?",
                        (language, digest, len(raw), stat.st_mtime, file_id),
                    )
                    stats["updated"] += 1
                else:
                    cur = conn.execute(
                        "INSERT INTO files (workspace_id, rel_path, language, sha256, size_bytes, mtime) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (workspace_id, rel_path, language, digest, len(raw), stat.st_mtime),
                    )
                    file_id = cur.lastrowid
                    stats["indexed"] += 1

                for sym in symbols:
                    conn.execute(
                        "INSERT INTO symbols "
                        "(file_id, workspace_id, rel_path, name, kind, start_line, end_line, signature, docstring) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (
                            file_id,
                            workspace_id,
                            rel_path,
                            sym.name,
                            sym.kind,
                            sym.start_line,
                            sym.end_line,
                            sym.signature,
                            sym.docstring,
                        ),
                    )
                stats["symbols"] += len(symbols)

                for dep in deps:
                    conn.execute(
                        "INSERT INTO dependencies (workspace_id, src_file, target, kind) VALUES (?, ?, ?, ?)",
                        (workspace_id, rel_path, dep.target, dep.kind),
                    )
                stats["dependencies"] += len(deps)

                for start_line, end_line, snippet in chunks:
                    conn.execute(
                        "INSERT INTO chunks_fts (workspace_id, file_id, rel_path, start_line, end_line, content) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (str(workspace_id), str(file_id), rel_path, start_line, end_line, snippet),
                    )

        self.db.mark_indexed(workspace_id)
        return stats
