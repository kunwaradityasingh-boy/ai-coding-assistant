"""Pure-stdlib static security scanner (Python AST + cross-language regex rules)."""
from __future__ import annotations

import ast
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


def _scan_python_ast(code: str) -> list[dict[str, Any]]:
    """Detect multi-line unsafe Python calls accurately via stdlib AST."""
    findings: list[dict[str, Any]] = []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return findings

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        lineno = int(getattr(node, "lineno", 1))
        func = node.func

        if isinstance(func, ast.Name) and func.id in ("eval", "exec"):
            findings.append(
                {
                    "line": lineno,
                    "severity": "HIGH",
                    "category": "code_execution",
                    "message": f"Avoid dynamic {func.id}() on untrusted input.",
                }
            )
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name):
            owner, attr = func.value.id, func.attr
            if owner == "subprocess" and attr in ("run", "Popen", "call", "check_output", "check_call"):
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        findings.append(
                            {
                                "line": lineno,
                                "severity": "HIGH",
                                "category": "command_injection",
                                "message": "Avoid subprocess with shell=True; pass an argument list instead.",
                            }
                        )
            elif owner == "pickle" and attr in ("load", "loads"):
                findings.append(
                    {
                        "line": lineno,
                        "severity": "HIGH",
                        "category": "unsafe_deserialization",
                        "message": "Untrusted pickle deserialization can execute arbitrary code.",
                    }
                )
            elif owner == "yaml" and attr == "load":
                has_safe = any(
                    kw.arg == "Loader" and isinstance(kw.value, ast.Attribute) and kw.value.attr == "SafeLoader"
                    for kw in node.keywords
                )
                if not has_safe:
                    findings.append(
                        {
                            "line": lineno,
                            "severity": "MEDIUM",
                            "category": "unsafe_yaml",
                            "message": "Use yaml.safe_load() or Loader=SafeLoader instead of yaml.load().",
                        }
                    )
    return findings


_JS_TS_RULES: list[tuple[str, str, str, str]] = [
    ("HIGH", "xss_sink", r"\.innerHTML\s*=", "Assigning innerHTML can introduce DOM XSS; prefer textContent."),
    ("HIGH", "xss_sink", r"dangerouslySetInnerHTML", "Avoid dangerouslySetInnerHTML with untrusted data."),
    ("HIGH", "xss_sink", r"\bdocument\.write\s*\(", "Avoid document.write(); use safe DOM construction."),
    ("HIGH", "code_execution", r"\bnew\s+Function\s*\(", "Avoid dynamic Function() constructor on untrusted input."),
]


def scan_security(code: str, language: str = "python") -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    seen: set[tuple[int, str]] = set()
    lang = language.lower()

    if lang == "python":
        for item in _scan_python_ast(code):
            key = (item["line"], item["category"])
            if key not in seen:
                seen.add(key)
                findings.append(item)

    active_rules = _RULES + (_JS_TS_RULES if lang in ("javascript", "typescript", "js", "ts") else [])

    for line_no, line in enumerate(code.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("#") or stripped.startswith("//"):
            continue
        for severity, category, pattern, message in active_rules:
            if (line_no, category) in seen:
                continue
            if re.search(pattern, line):
                seen.add((line_no, category))
                findings.append(
                    {
                        "line": line_no,
                        "severity": severity,
                        "category": category,
                        "message": message,
                    }
                )

    findings.sort(key=lambda f: (f["line"], f["severity"]))
    return {
        "language": language,
        "count": len(findings),
        "findings": findings,
    }
