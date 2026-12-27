"""Read-only Git status and diff helpers for workspace review."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any


def get_git_status(root: Path) -> dict[str, Any]:
    try:
        res = subprocess.run(
            ["git", "status", "--short"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
        )
        lines = [ln for ln in res.stdout.splitlines() if ln.strip()]
        return {"available": res.returncode == 0, "changes": lines, "count": len(lines)}
    except Exception:
        return {"available": False, "changes": [], "count": 0}


def get_git_diff(root: Path, max_chars: int = 16_000) -> dict[str, Any]:
    try:
        res = subprocess.run(
            ["git", "diff", "--no-color"],
            cwd=str(root),
            capture_output=True,
            text=True,
            timeout=5,
            shell=False,
        )
        diff = res.stdout or ""
        truncated = len(diff) > max_chars
        if truncated:
            diff = diff[:max_chars] + "\n... [diff truncated]"
        return {"available": res.returncode == 0, "diff": diff, "truncated": truncated}
    except Exception:
        return {"available": False, "diff": "", "truncated": False}
