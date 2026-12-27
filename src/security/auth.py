"""Optional bearer-token authentication guard for non-loopback deployments."""
from __future__ import annotations

import hmac
import os


def is_auth_enabled() -> bool:
    return bool(os.getenv("ASSISTANT_API_TOKEN", "").strip())


def verify_bearer_token(auth_header: str | None) -> bool:
    expected = os.getenv("ASSISTANT_API_TOKEN", "").strip()
    if not expected:
        return True
    if not auth_header or not auth_header.startswith("Bearer "):
        return False
    provided = auth_header[7:].strip()
    return hmac.compare_digest(provided, expected)
