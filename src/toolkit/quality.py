"""Deterministic code quality and performance heuristic analyzer."""
from __future__ import annotations

import ast
import re
from typing import Any


def analyze_quality(code: str, language: str = "python") -> dict[str, Any]:
    hints: list[dict[str, Any]] = []
    lines = code.splitlines()

    if language == "python":
        try:
            tree = ast.parse(code)
            seen_imports: set[str] = set()
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    end = getattr(node, "end_lineno", node.lineno) or node.lineno
                    length = end - node.lineno + 1
                    if length > 50:
                        hints.append(
                            {
                                "line": node.lineno,
                                "category": "maintainability",
                                "message": f"Function '{node.name}' is {length} lines long; consider splitting it.",
                            }
                        )
                elif isinstance(node, ast.ExceptHandler) and node.type is None:
                    hints.append(
                        {
                            "line": node.lineno,
                            "category": "reliability",
                            "message": "Bare 'except:' catches SystemExit/KeyboardInterrupt; catch a specific exception.",
                        }
                    )
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name in seen_imports:
                            hints.append(
                                {
                                    "line": node.lineno,
                                    "category": "cleanup",
                                    "message": f"Duplicate import '{alias.name}'.",
                                }
                            )
                        seen_imports.add(alias.name)
        except SyntaxError as err:
            hints.append(
                {
                    "line": err.lineno or 1,
                    "category": "syntax",
                    "message": f"SyntaxError: {err.msg}",
                }
            )

    for idx, line in enumerate(lines, start=1):
        if len(line) > 120:
            hints.append(
                {
                    "line": idx,
                    "category": "style",
                    "message": f"Line exceeds 120 characters ({len(line)}).",
                }
            )
        if re.search(r"TODO|FIXME|HACK", line):
            hints.append(
                {
                    "line": idx,
                    "category": "todo",
                    "message": "Outstanding TODO/FIXME/HACK marker found.",
                }
            )

    return {
        "language": language,
        "lines": len(lines),
        "count": len(hints),
        "hints": hints[:100],
    }
