"""Execution isolation abstraction and truthful backend reporting.

NOTE: Local subprocess execution is NOT a kernel-level OS sandbox.
When `REQUIRE_STRICT_SANDBOX=true` is set, execution fails closed instead of
running code under unrestricted user privileges.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class IsolationPolicy:
    """Limits applied to local code execution backends."""
    backend_name: str = "local-subprocess"
    os_sandbox_enforced: bool = False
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
        max_memory_mb=int(os.getenv("EXEC_MAX_MEMORY_MB", "128")),
        max_timeout_seconds=int(os.getenv("EXEC_MAX_TIMEOUT_SECONDS", "10")),
        max_output_bytes=64 * 1024,
        allow_network=False,
    )


def check_execution_allowed() -> tuple[bool, str | None]:
    """Fail closed when strict OS-level sandboxing is required but unavailable."""
    policy = get_isolation_policy()
    if is_strict_sandbox_required() and not policy.os_sandbox_enforced:
        return (
            False,
            "Strict OS-level sandbox is required (REQUIRE_STRICT_SANDBOX=true), "
            "but only 'local-subprocess' is available. Refusing execution.",
        )
    return True, None
