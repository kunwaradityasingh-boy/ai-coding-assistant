"""Symbol and import/dependency extractors (Python AST + lightweight regex)."""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class SymbolRecord:
    name: str
    kind: str
    start_line: int
    end_line: int
    signature: str
    docstring: str


@dataclass(frozen=True)
class DependencyRecord:
    target: str
    kind: str


def _strip_c_style_comments(code: str) -> str:
    return re.sub(
        r"//[^\n]*|/\*[\s\S]*?\*/",
        lambda m: "\n" * m.group(0).count("\n"),
        code,
    )


def _line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def extract_symbols_and_deps(
    content: str, language: str
) -> tuple[list[SymbolRecord], list[DependencyRecord]]:
    """Extract symbols and dependencies without executing repository code."""
    if language == "python":
        return _extract_python(content)
    if language == "java":
        return _extract_java(content)
    if language in ("c", "cpp"):
        return _extract_c_cpp(content)
    if language in ("javascript", "typescript"):
        return _extract_js_ts(content)
    return [], []


def _extract_python(content: str) -> tuple[list[SymbolRecord], list[DependencyRecord]]:
    symbols: list[SymbolRecord] = []
    deps: list[DependencyRecord] = []
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return symbols, deps

    lines = content.splitlines()

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            end_line = getattr(node, "end_lineno", node.lineno) or node.lineno
            sig = lines[node.lineno - 1].strip() if node.lineno - 1 < len(lines) else f"class {node.name}"
            doc = (ast.get_docstring(node) or "").splitlines()[0] if ast.get_docstring(node) else ""
            symbols.append(
                SymbolRecord(node.name, "class", node.lineno, end_line, sig[:160], doc[:200])
            )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end_line = getattr(node, "end_lineno", node.lineno) or node.lineno
            sig = lines[node.lineno - 1].strip() if node.lineno - 1 < len(lines) else f"def {node.name}"
            doc = (ast.get_docstring(node) or "").splitlines()[0] if ast.get_docstring(node) else ""
            symbols.append(
                SymbolRecord(node.name, "function", node.lineno, end_line, sig[:160], doc[:200])
            )
        elif isinstance(node, ast.Import):
            for alias in node.names:
                deps.append(DependencyRecord(alias.name, "import"))
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                deps.append(DependencyRecord(node.module, "from_import"))

    symbols.sort(key=lambda s: (s.start_line, s.name))
    return symbols, deps


def _extract_java(content: str) -> tuple[list[SymbolRecord], list[DependencyRecord]]:
    cleaned = _strip_c_style_comments(content)
    symbols: list[SymbolRecord] = []
    deps: list[DependencyRecord] = []

    for m in re.finditer(r"\b(?:public\s+|private\s+|protected\s+)?(?:abstract\s+|final\s+)?(class|interface|enum|record)\s+([A-Za-z_][A-Za-z0-9_]*)", cleaned):
        ln = _line_number(cleaned, m.start())
        symbols.append(SymbolRecord(m.group(2), m.group(1), ln, ln, m.group(0).strip()[:160], ""))

    for m in re.finditer(r"\bimport\s+(?:static\s+)?([A-Za-z0-9_.*]+)\s*;", cleaned):
        deps.append(DependencyRecord(m.group(1), "import"))

    return symbols, deps


def _extract_c_cpp(content: str) -> tuple[list[SymbolRecord], list[DependencyRecord]]:
    cleaned = _strip_c_style_comments(content)
    symbols: list[SymbolRecord] = []
    deps: list[DependencyRecord] = []

    for m in re.finditer(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', cleaned, re.MULTILINE):
        deps.append(DependencyRecord(m.group(1), "include"))

    for m in re.finditer(r"\b(class|struct|enum)\s+([A-Za-z_][A-Za-z0-9_]*)", cleaned):
        ln = _line_number(cleaned, m.start())
        symbols.append(SymbolRecord(m.group(2), m.group(1), ln, ln, m.group(0).strip()[:160], ""))

    for m in re.finditer(r"^\s*(?:[A-Za-z_][A-Za-z0-9_:*&<> ]+\s+)([A-Za-z_][A-Za-z0-9_]*)\s*\([^;{}]*\)\s*\{", cleaned, re.MULTILINE):
        name = m.group(1)
        if name in ("if", "for", "while", "switch", "catch"):
            continue
        ln = _line_number(cleaned, m.start())
        sig = m.group(0).strip().rstrip("{").strip()[:160]
        symbols.append(SymbolRecord(name, "function", ln, ln, sig, ""))

    return symbols, deps


def _extract_js_ts(content: str) -> tuple[list[SymbolRecord], list[DependencyRecord]]:
    cleaned = _strip_c_style_comments(content)
    symbols: list[SymbolRecord] = []
    deps: list[DependencyRecord] = []

    for m in re.finditer(r"\b(?:export\s+)?(?:default\s+)?(class|interface|type)\s+([A-Za-z_$][A-Za-z0-9_$]*)", cleaned):
        ln = _line_number(cleaned, m.start())
        symbols.append(SymbolRecord(m.group(2), m.group(1), ln, ln, m.group(0).strip()[:160], ""))

    for m in re.finditer(r"\b(?:export\s+)?(?:async\s+)?function\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*\(", cleaned):
        ln = _line_number(cleaned, m.start())
        symbols.append(SymbolRecord(m.group(1), "function", ln, ln, m.group(0).strip()[:160], ""))

    for m in re.finditer(r"\b(?:import|export)\s+[^;]*?\bfrom\s+['\"]([^'\"]+)['\"]", cleaned):
        deps.append(DependencyRecord(m.group(1), "import"))

    for m in re.finditer(r"\brequire\(\s*['\"]([^'\"]+)['\"]\s*\)", cleaned):
        deps.append(DependencyRecord(m.group(1), "require"))

    return symbols, deps
