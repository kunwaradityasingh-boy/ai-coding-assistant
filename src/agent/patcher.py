"""Pure-stdlib unified diff generation and atomic path-guarded file patching."""
from __future__ import annotations

import difflib
import hashlib
import os
import tempfile
import time
from pathlib import Path

from src.workspace.path_guard import resolve_safe_path

MAX_PATCH_CONTENT_BYTES = 256 * 1024  # 256 KB ceiling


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
    """Atomically write `content` strictly inside `root` after path/secret/size validation."""
    encoded_size = len(content.encode("utf-8"))
    if encoded_size > MAX_PATCH_CONTENT_BYTES:
        raise ValueError(
            f"Patch content exceeds maximum allowed size of {MAX_PATCH_CONTENT_BYTES // 1024} KB."
        )

    target = resolve_safe_path(root, rel_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(
        prefix=".patch_tmp_",
        dir=str(target.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
            fh.write(content)
            fh.flush()
            os.fsync(fh.fileno())
        last_err: PermissionError | None = None
        for attempt in range(4):
            try:
                os.replace(tmp_name, target)
                last_err = None
                break
            except PermissionError as err:
                last_err = err
                if attempt < 3:
                    time.sleep(0.05 * (attempt + 1))
        if last_err is not None:
            raise last_err
    except Exception:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass
        raise

    return target
