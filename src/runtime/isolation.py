"""Execution isolation abstraction and truthful backend reporting.

NOTE: Local subprocess execution is NOT a kernel-level OS sandbox.
When `REQUIRE_STRICT_SANDBOX=true` is set, execution fails closed instead of
running code under unrestricted user privileges.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from src.runtime.windows_job import is_windows_job_object_available


@dataclass(frozen=True)
class IsolationPolicy:
    """Limits applied to local code execution backends."""
    backend_name: str = "local-subprocess"
    os_sandbox_enforced: bool = False
    job_object_available: bool = False
    max_memory_mb: int = 128
    max_timeout_seconds: int = 10
    max_output_bytes: int = 64 * 1024
    allow_network: bool = False


def is_strict_sandbox_required() -> bool:
    return os.getenv("REQUIRE_STRICT_SANDBOX", "false").strip().lower() in (
        "1",
        "true",
        "yes",
    )


def get_isolation_policy() -> IsolationPolicy:
    return IsolationPolicy(
        backend_name="local-subprocess",
        os_sandbox_enforced=False,
        job_object_available=is_windows_job_object_available(),
        max_memory_mb=int(os.getenv("EXEC_MAX_MEMORY_MB", "128")),
        max_timeout_seconds=int(os.getenv("EXEC_MAX_TIMEOUT_SECONDS", "10")),
        max_output_bytes=64 * 1024,
        allow_network=False,
    )


def get_execution_policy_mode() -> str:
    """Return execution permission mode:
    - `none` / `analysis_only`: refuse all code execution
    - `restricted`: local subprocess with policy limits (default)
    - `approved`: explicitly approved local execution
    """
    mode = os.getenv("EXECUTION_POLICY", "restricted").strip().lower()
    if mode not in ("none", "analysis_only", "restricted", "approved"):
        return "analysis_only"
    return mode


def check_execution_allowed() -> tuple[bool, str | None]:
    """Fail closed when execution policy disables execution or strict OS
    sandboxing is required but unavailable.
    """
    mode = get_execution_policy_mode()
    if mode in ("none", "analysis_only"):
        return (
            False,
            f"Code execution is disabled by EXECUTION_POLICY='{mode}'.",
        )
    policy = get_isolation_policy()
    if is_strict_sandbox_required() and not policy.os_sandbox_enforced:
        return (
            False,
            "Strict OS-level sandbox is required (REQUIRE_STRICT_SANDBOX=true), "
            "but only 'local-subprocess' is available. Refusing execution.",
        )
    return True, None
