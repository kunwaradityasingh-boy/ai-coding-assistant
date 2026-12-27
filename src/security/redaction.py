"""Centralized secret redaction helper."""
from __future__ import annotations

import re

_SECRET_PATTERN = re.compile(
    r"(AIzaSy[A-Za-z0-9_-]{20,}|AQ\.[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|Bearer\s+[A-Za-z0-9._-]+)"
)


def redact_secrets(text: str) -> str:
    if not text:
        return ""
    return _SECRET_PATTERN.sub("[REDACTED]", str(text))
