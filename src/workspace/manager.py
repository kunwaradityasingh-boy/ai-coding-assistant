"""Workspace registration, safe directory tree listing, and file reading."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from src.indexing.db import IndexDB
from src.workspace.ignore import is_ignored_rel_path, load_gitignore_patterns
from src.workspace.path_guard import (
    MAX_INDEX_FILE_BYTES,
    PathSecurityError,
    detect_language,
    is_allowed_index_file,
    is_binary_file,
    resolve_safe_path,
)

_PROTECTED_SYSTEM_ROOTS = (
    Path("C:/Windows"),
    Path("C:/Program Files"),
    Path("C:/Program Files (x86)"),
    Path("C:/ProgramData"),
    Path("/etc"),
    Path("/proc"),
    Path("/sys"),
    Path("/dev"),
    Path("/usr"),
    Path("/bin"),
    Path("/sbin"),
    Path("/root"),
)


def _get_allowed_workspace_roots() -> list[Path] | None:
    raw = os.getenv("ALLOWED_WORKSPACE_ROOTS", "").strip()
    if not raw:
        return None
    roots: list[Path] = []
    for item in raw.split(os.pathsep):
        item = item.strip()
        if item:
            roots.append(Path(item).expanduser().resolve())
    return roots or None


def _validate_workspace_root(root: Path) -> None:
    # Reject filesystem root (e.g. C:\ or /)
    if root == root.parent:
        raise PathSecurityError("Registering a filesystem root as a workspace is not allowed.")

    for sys_root in _PROTECTED_SYSTEM_ROOTS:
        try:
            sys_resolved = sys_root.resolve()
        except OSError:
            continue
        if root == sys_resolved or root.is_relative_to(sys_resolved):
            raise PathSecurityError(f"Protected system directory cannot be registered: {root}")

    allowed_roots = _get_allowed_workspace_roots()
    if allowed_roots is not None:
        if not any(root == a or root.is_relative_to(a) for a in allowed_roots):
            raise PathSecurityError(
                "Workspace path is outside ALLOWED_WORKSPACE_ROOTS."
            )


class WorkspaceManager:
    """Manages local workspaces backed by SQLite metadata storage."""

    def __init__(self, db: IndexDB | None = None):
        self.db = db or IndexDB()

    def register_workspace(self, root_path: str, name: str | None = None) -> dict[str, Any]:
        if not root_path or not isinstance(root_path, str):
            raise ValueError("Workspace root_path is required.")
        root = Path(root_path).expanduser().resolve()
        if not root.exists() or not root.is_dir():
            raise ValueError(f"Workspace directory does not exist: {root_path}")
        _validate_workspace_root(root)
        ws_name = (name or root.name or "workspace").strip()
        return self.db.upsert_workspace(name=ws_name, root_path=str(root))

    def list_workspaces(self) -> list[dict[str, Any]]:
        return self.db.list_workspaces()

    def get_workspace(self, workspace_id: int) -> dict[str, Any] | None:
        return self.db.get_workspace(workspace_id)

    def delete_workspace(self, workspace_id: int) -> bool:
        return self.db.delete_workspace(workspace_id)

    def list_tree(self, workspace_id: int, max_entries: int = 1000) -> dict[str, Any]:
        ws = self.db.get_workspace(workspace_id)
        if ws is None:
            raise KeyError(f"Workspace {workspace_id} not found.")
        root = Path(ws["root_path"]).resolve()
        gitignore = load_gitignore_patterns(root)

        entries: list[dict[str, Any]] = []
        truncated = False

        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            current = Path(dirpath)
            rel_dir = current.relative_to(root).as_posix()
            if rel_dir == ".":
                rel_dir = ""

            # Filter ignored/symlink-escaping subdirectories in-place
            kept_dirs: list[str] = []
            for dname in sorted(dirnames):
                dpath = current / dname
                drel = f"{rel_dir}/{dname}".lstrip("/")
                if is_ignored_rel_path(drel, is_dir=True, extra_patterns=gitignore):
                    continue
                if os.path.islink(dpath):
                    continue
                kept_dirs.append(dname)
            dirnames[:] = kept_dirs

            for fname in sorted(filenames):
                if len(entries) >= max_entries:
                    truncated = True
                    break
                fpath = current / fname
                frel = f"{rel_dir}/{fname}".lstrip("/")
                if is_ignored_rel_path(frel, is_dir=False, extra_patterns=gitignore):
                    continue
                allowed, reason = is_allowed_index_file(root, fpath)
                if not allowed and reason in ("secret_file", "symlink_escape", "invalid_symlink"):
                    continue
                try:
                    size = fpath.stat().st_size
                except OSError:
                    continue
                entries.append(
                    {
                        "path": frel,
                        "name": fname,
                        "language": detect_language(fpath),
                        "size_bytes": size,
                        "indexable": allowed,
                    }
                )
            if truncated:
                break

        return {
            "workspace_id": workspace_id,
            "root_path": str(root),
            "files": entries,
            "total": len(entries),
            "truncated": truncated,
        }

    def read_file(self, workspace_id: int, rel_path: str) -> dict[str, Any]:
        ws = self.db.get_workspace(workspace_id)
        if ws is None:
            raise KeyError(f"Workspace {workspace_id} not found.")
        root = Path(ws["root_path"]).resolve()
        target = resolve_safe_path(root, rel_path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {rel_path}")
        size = target.stat().st_size
        if size > MAX_INDEX_FILE_BYTES:
            raise PathSecurityError(f"File exceeds {MAX_INDEX_FILE_BYTES // 1024} KB limit.")
        if is_binary_file(target):
            raise PathSecurityError("Binary files cannot be read as text.")
        content = target.read_text(encoding="utf-8", errors="replace")
        return {
            "workspace_id": workspace_id,
            "path": target.relative_to(root).as_posix(),
            "language": detect_language(target),
            "size_bytes": size,
            "content": content,
        }
