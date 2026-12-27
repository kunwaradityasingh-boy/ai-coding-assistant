"""Pure-stdlib static security scanner returning exact line-level findings."""
from __future__ import annotations

import re
from typing import Any

_RULES: list[tuple[str, str, str, str]] = [
    ("HIGH", "code_execution", r"\b(eval|exec)\s*\(", "Avoid dynamic eval/exec on untrusted input."),
    ("HIGH", "command_injection", r"shell\s*=\s*True", "Avoid shell=True; pass an argument list instead."),
    ("HIGH", "hardcoded_secret", r"(AIzaSy[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,})", "Possible hardcoded API key or token."),
    ("HIGH", "unsafe_deserialization", r"\bpickle\.loads?\s*\(", "Untrusted pickle deserialization can execute code."),
    ("MEDIUM", "unsafe_yaml", r"\byaml\.load\s*\((?![^)]*SafeLoader)", "Use yaml.safe_load() instead of yaml.load()."),
    ("MEDIUM", "sql_format", r"(SELECT|INSERT|UPDATE|DELETE)\b.*(f['\"]|\.format\(|%\s*\()", "Possible SQL injection; use parameterized queries."),
    ("LOW", "weak_hash", r"\bhashlib\.(md5|sha1)\s*\(", "MD5/SHA-1 are weak for security purposes; prefer SHA-256."),
]


def scan_security(code: str, language: str = "python") -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    for line_no, line in enumerate(code.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith("//"):
            continue
        for severity, category, pattern, message in _RULES:
            if re.search(pattern, line):
                findings.append(
                    {
                        "line": line_no,
                        "severity": severity,
                        "category": category,
                        "message": message,
                    }
                )
    return {
        "language": language,
        "count": len(findings),
        "findings": findings,
    }
