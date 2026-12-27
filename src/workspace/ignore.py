"""Directory/file ignore matching with sensible defaults and .gitignore support."""
from __future__ import annotations

import fnmatch
from pathlib import Path

DEFAULT_IGNORED_DIRS = frozenset({
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".assistant_data",
    ".scratch",
    "dist",
    "build",
    "target",
    ".idea",
    ".vscode",
})

DEFAULT_IGNORED_PATTERNS = (
    "*.pyc",
    "*.pyo",
    "*.class",
    "*.o",
    "*.obj",
    "*.exe",
    "*.dll",
    "*.so",
    "*.dylib",
    "*.db",
    "*.sqlite",
    "*.sqlite3",
    "*.png",
    "*.jpg",
    "*.jpeg",
    "*.gif",
    "*.webp",
    "*.ico",
    "*.pdf",
    "*.zip",
    "*.tar",
    "*.gz",
    "*.woff",
    "*.woff2",
)


def load_gitignore_patterns(root: Path) -> list[str]:
    """Load simple glob patterns from root .gitignore if present."""
    gitignore = root / ".gitignore"
    if not gitignore.is_file():
        return []
    patterns: list[str] = []
    try:
        for raw in gitignore.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("!"):
                continue
            patterns.append(line.rstrip("/"))
    except OSError:
        return []
    return patterns


def is_ignored_rel_path(
    rel_path: str,
    *,
    is_dir: bool = False,
    extra_patterns: list[str] | None = None,
) -> bool:
    """Return True if a workspace-relative POSIX path should be ignored."""
    normalized = rel_path.replace("\\", "/").strip("/")
    if not normalized:
        return False
    parts = normalized.split("/")
    name = parts[-1]

    if any(part in DEFAULT_IGNORED_DIRS for part in parts):
        return True

    for pat in DEFAULT_IGNORED_PATTERNS:
        if fnmatch.fnmatch(name, pat) or fnmatch.fnmatch(normalized, pat):
            return True

    if extra_patterns:
        for pat in extra_patterns:
            clean = pat.lstrip("/")
            if not clean:
                continue
            if fnmatch.fnmatch(name, clean) or fnmatch.fnmatch(normalized, clean):
                return True
            if is_dir and part_matches(parts, clean):
                return True
            if "/" not in clean and part_matches(parts, clean):
                return True

    return False


def part_matches(parts: list[str], pattern: str) -> bool:
    return any(fnmatch.fnmatch(part, pattern) for part in parts)
