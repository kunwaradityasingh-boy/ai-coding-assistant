"""Strict workspace path validation, secret denylist, and binary checks."""
from __future__ import annotations

import fnmatch
import os
import stat
from pathlib import Path

_FILE_ATTRIBUTE_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x0400)


def _is_reparse_point_or_symlink(path: Path) -> bool:
    """Detect POSIX symlinks and Windows junctions/reparse points."""
    try:
        if os.path.islink(path):
            return True
        st = os.lstat(path)
        attrs = getattr(st, "st_file_attributes", 0)
        if attrs and (attrs & _FILE_ATTRIBUTE_REPARSE_POINT):
            return True
    except OSError:
        return False
    return False

MAX_INDEX_FILE_BYTES = 256 * 1024  # 256 KB ceiling for low-RAM safety

SECRET_FILE_PATTERNS = (
    ".env",
    ".env.*",
    "*.pem",
    "*.key",
    "*.p12",
    "*.pfx",
    "id_rsa",
    "id_rsa.*",
    "id_ed25519",
    "id_ed25519.*",
    "credentials.json",
    "secrets.json",
    "secrets.yaml",
    "secrets.yml",
)

ALLOWED_EXTENSIONS = frozenset({
    ".py",
    ".java",
    ".c",
    ".h",
    ".cpp",
    ".cc",
    ".cxx",
    ".hpp",
    ".js",
    ".mjs",
    ".cjs",
    ".jsx",
    ".ts",
    ".tsx",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".md",
    ".txt",
    ".html",
    ".css",
    ".sql",
    ".sh",
    ".ps1",
})

EXTENSION_TO_LANGUAGE = {
    ".py": "python",
    ".java": "java",
    ".c": "c",
    ".h": "c",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".json": "json",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".md": "markdown",
    ".html": "html",
    ".css": "css",
    ".sql": "sql",
    ".sh": "shell",
    ".ps1": "powershell",
}


WINDOWS_RESERVED_NAMES = frozenset({
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
})

PROTECTED_DIR_SEGMENTS = frozenset({".git"})


class PathSecurityError(ValueError):
    """Raised when a path escapes the workspace or targets a denied file."""


def _has_protected_segment(rel_path: str) -> str | None:
    """Return offending segment if path targets `.git` internals or reserved Windows names."""
    normalized = rel_path.replace("\\", "/")
    for segment in normalized.split("/"):
        if not segment or segment in (".", ".."):
            continue
        low = segment.lower()
        if low in PROTECTED_DIR_SEGMENTS:
            return segment
        stem = low.split(".", 1)[0]
        if stem in WINDOWS_RESERVED_NAMES:
            return segment
    return None


def is_secret_filename(name: str) -> bool:
    lower = name.lower()
    if lower == ".env.example":
        return False
    return any(fnmatch.fnmatch(lower, pat) for pat in SECRET_FILE_PATTERNS)


def detect_language(path: Path) -> str:
    return EXTENSION_TO_LANGUAGE.get(path.suffix.lower(), "text")


def is_binary_file(path: Path, sample_size: int = 4096) -> bool:
    try:
        with path.open("rb") as fh:
            chunk = fh.read(sample_size)
        return b"\x00" in chunk
    except OSError:
        return True


def resolve_safe_path(root: Path, rel_path: str) -> Path:
    """Resolve `rel_path` strictly inside `root`, rejecting traversal,
    symlinks escaping root, and secret filenames.
    """
    if not isinstance(rel_path, str) or not rel_path.strip():
        raise PathSecurityError("Path must be a non-empty string.")

    cleaned = rel_path.replace("\\", "/")
    if cleaned.startswith("/") or (len(cleaned) >= 2 and cleaned[1] == ":"):
        raise PathSecurityError("Absolute paths are not allowed.")

    if "\x00" in rel_path:
        raise PathSecurityError("Null bytes are not allowed in paths.")

    protected = _has_protected_segment(cleaned)
    if protected is not None:
        raise PathSecurityError(f"Access to protected path segment '{protected}' is denied.")

    root_resolved = root.resolve()
    candidate = root_resolved / rel_path

    # Explicit symlink / Windows junction (reparse point) check before resolve
    try:
        if _is_reparse_point_or_symlink(candidate):
            target = candidate.resolve()
            if not target.is_relative_to(root_resolved):
                raise PathSecurityError("Symlink or junction target escapes workspace root.")
    except OSError as err:
        raise PathSecurityError("Invalid symlink target.") from err

    try:
        resolved = candidate.resolve()
    except OSError as err:
        raise PathSecurityError("Path could not be resolved safely.") from err

    if not resolved.is_relative_to(root_resolved):
        raise PathSecurityError("Path escapes workspace root.")

    if is_secret_filename(resolved.name):
        raise PathSecurityError(f"Access to secret file '{resolved.name}' is denied.")

    rel_resolved = resolved.relative_to(root_resolved).as_posix()
    protected_resolved = _has_protected_segment(rel_resolved)
    if protected_resolved is not None:
        raise PathSecurityError(
            f"Access to protected path segment '{protected_resolved}' is denied."
        )

    return resolved


def is_allowed_index_file(root: Path, file_path: Path) -> tuple[bool, str]:
    """Check whether a file is safe and eligible for repository indexing."""
    if os.path.islink(file_path):
        try:
            target = file_path.resolve()
            if not target.is_relative_to(root.resolve()):
                return False, "symlink_escape"
        except OSError:
            return False, "invalid_symlink"

    if is_secret_filename(file_path.name):
        return False, "secret_file"

    if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        return False, "unsupported_extension"

    try:
        size = file_path.stat().st_size
    except OSError:
        return False, "stat_error"

    if size > MAX_INDEX_FILE_BYTES:
        return False, "oversized"

    if is_binary_file(file_path):
        return False, "binary_file"

    return True, "ok"
