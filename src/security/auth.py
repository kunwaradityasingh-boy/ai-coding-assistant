"""Bearer-token authentication and workspace authorization helpers."""
from __future__ import annotations

import hmac
import hashlib
import ipaddress
import os
import time
from typing import Iterable

_REVOKED_TOKEN_DIGESTS: set[str] = set()
_REVOCATION_STORE = None


def configure_revocation_store(store) -> None:
    """Attach an optional persistent store exposing revoke_token_digest / is_token_digest_revoked."""
    global _REVOCATION_STORE
    _REVOCATION_STORE = store


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def revoke_token(token: str) -> None:
    """Revoke a token by SHA-256 digest (in-memory and persistent store if attached)."""
    cleaned = token.strip()
    if cleaned:
        digest = _token_digest(cleaned)
        _REVOKED_TOKEN_DIGESTS.add(digest)
        if _REVOCATION_STORE is not None:
            _REVOCATION_STORE.revoke_token_digest(digest)


def clear_revoked_tokens() -> None:
    _REVOKED_TOKEN_DIGESTS.clear()


def is_token_revoked(token: str) -> bool:
    digest = _token_digest(token)
    if digest in _REVOKED_TOKEN_DIGESTS:
        return True
    if _REVOCATION_STORE is not None and _REVOCATION_STORE.is_token_digest_revoked(digest):
        return True
    env_revoked = os.getenv("ASSISTANT_REVOKED_TOKENS", "").strip()
    if env_revoked:
        for item in env_revoked.split(","):
            cand = item.strip()
            if not cand:
                continue
            if hmac.compare_digest(cand, token) or hmac.compare_digest(cand, digest):
                return True
    return False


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
    if is_token_revoked(provided):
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
