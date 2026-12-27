"""Pure-stdlib unified diff generation and path-guarded file patching."""
from __future__ import annotations

import difflib
import hashlib
from pathlib import Path

from src.workspace.path_guard import resolve_safe_path


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_unified_diff(
    rel_path: str,
    original_content: str,
    proposed_content: str,
) -> str:
    lines = list(
        difflib.unified_diff(
            original_content.splitlines(keepends=True),
            proposed_content.splitlines(keepends=True),
            fromfile=f"a/{rel_path}",
            tofile=f"b/{rel_path}",
        )
    )
    return "".join(lines)


def read_target_snapshot(root: Path, rel_path: str) -> tuple[Path, bool, str, str | None]:
    """Safely resolve and snapshot a target workspace file (never modifies disk)."""
    target = resolve_safe_path(root, rel_path)
    if target.is_file():
        content = target.read_text(encoding="utf-8", errors="replace")
        return target, True, content, sha256_text(content)
    return target, False, "", None


def apply_content_safely(root: Path, rel_path: str, content: str) -> Path:
    """Write `content` strictly inside `root` after path/secret validation."""
    target = resolve_safe_path(root, rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target
