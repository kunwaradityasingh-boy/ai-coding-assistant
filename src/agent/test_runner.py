"""Safe workspace-scoped post-patch test runner for Agent 2.0."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from src.runtime.isolation import check_execution_allowed
from src.runtime.process_utils import run_managed_process
from src.runtime.python_runner import _build_safe_env
from src.workspace.path_guard import PathSecurityError, resolve_safe_path


def run_selected_tests(
    workspace_root: Path,
    test_paths: list[str],
    *,
    timeout: int = 30,
) -> dict[str, Any]:
    """Run explicitly selected workspace test files via pytest inside isolation policy."""
    allowed, reason = check_execution_allowed()
    if not allowed:
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": reason or "Test execution blocked by isolation policy.",
            "timed_out": False,
            "selected_tests": [],
        }

    safe_targets: list[str] = []
    for raw in test_paths:
        cleaned = raw.strip()
        if not cleaned or cleaned.startswith("pytest"):
            continue
        try:
            resolved = resolve_safe_path(workspace_root, cleaned)
        except PathSecurityError:
            continue
        if resolved.is_file() and resolved.suffix == ".py":
            safe_targets.append(str(resolved.relative_to(workspace_root.resolve()).as_posix()))

    if not safe_targets:
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "No valid workspace test files matched the impact selection.",
            "timed_out": False,
            "selected_tests": [],
        }

    cmd = [sys.executable, "-m", "pytest", *safe_targets, "-q"]
    rc, stdout, stderr, timed_out = run_managed_process(
        cmd,
        timeout=timeout,
        cwd=str(workspace_root.resolve()),
        env=_build_safe_env(),
        max_memory_mb=512,
        max_processes=16,
    )
    return {
        "success": (rc == 0 and not timed_out),
        "return_code": rc,
        "stdout": stdout,
        "stderr": stderr,
        "timed_out": timed_out,
        "selected_tests": safe_targets,
    }
