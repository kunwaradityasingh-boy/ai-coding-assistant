"""Bearer-token authentication and workspace authorization helpers."""
from __future__ import annotations

import hmac
import ipaddress
import os
import time
from typing import Iterable


def is_loopback_host(host: str | None) -> bool:
    """Return True if host/IP refers strictly to a local loopback interface."""
    if not host:
        return True
    cleaned = host.strip().lower().strip("[]")
    if cleaned in ("localhost", "testclient"):
        return True
    try:
        return ipaddress.ip_address(cleaned).is_loopback
    except ValueError:
        return False


def get_configured_token() -> str:
    return os.getenv("ASSISTANT_API_TOKEN", "").strip()


def is_auth_enabled() -> bool:
    return bool(get_configured_token())


def is_auth_required(remote_addr: str | None = None) -> bool:
    """Require authentication when a token is configured, REQUIRE_AUTH is true,
    or the client address is non-loopback.
    """
    if os.getenv("REQUIRE_AUTH", "false").strip().lower() in ("1", "true", "yes"):
        return True
    if is_auth_enabled():
        return True
    if remote_addr and not is_loopback_host(remote_addr):
        return True
    return False


def _is_token_expired() -> bool:
    raw = os.getenv("ASSISTANT_API_TOKEN_EXPIRES_AT", "").strip()
    if not raw:
        return False
    try:
        expires_at = float(raw)
    except ValueError:
        # Invalid expiration value fails closed.
        return True
    return time.time() >= expires_at


def verify_bearer_token(auth_header: str | None) -> bool:
    expected = get_configured_token()
    if not expected:
        if os.getenv("REQUIRE_AUTH", "false").strip().lower() in ("1", "true", "yes"):
            return False
        return True
    if _is_token_expired():
        return False
    if not auth_header or not auth_header.startswith("Bearer "):
        return False
    provided = auth_header[7:].strip()
    if not provided:
        return False
    return hmac.compare_digest(provided, expected)


def get_allowed_workspace_ids() -> set[int] | None:
    """Optional comma-separated workspace ID allowlist for token authorization.

    Returns None when unrestricted (all workspaces allowed for valid token).
    """
    raw = os.getenv("ASSISTANT_ALLOWED_WORKSPACES", "").strip()
    if not raw:
        return None
    allowed: set[int] = set()
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            allowed.add(int(part))
    return allowed


def is_workspace_authorized(
    workspace_id: int | None,
    allowed_ids: Iterable[int] | None = None,
) -> bool:
    if workspace_id is None:
        return True
    effective = get_allowed_workspace_ids() if allowed_ids is None else set(allowed_ids)
    if effective is None:
        return True
    return workspace_id in effective
