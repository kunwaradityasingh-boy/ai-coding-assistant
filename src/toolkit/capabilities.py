"""Honest live detection of installed language compilers and runtimes."""
from __future__ import annotations

import shutil
import subprocess
import sys
from typing import Any


def _probe_version(binary: str, flag: str = "--version") -> str | None:
    try:
        res = subprocess.run(
            [binary, flag],
            capture_output=True,
            text=True,
            timeout=4,
            shell=False,
        )
        out = (res.stdout or res.stderr or "").strip().splitlines()
        return out[0][:120] if out else None
    except Exception:
        return None


def detect_language_capabilities() -> dict[str, dict[str, Any]]:
    """Return actual verified capabilities on this host without fabricating support."""
    py_ok = bool(sys.executable)
    javac = shutil.which("javac")
    java = shutil.which("java")
    gcc = shutil.which("gcc")
    gpp = shutil.which("g++")
    node = shutil.which("node")
    tsc = shutil.which("tsc")
    flake8 = shutil.which("flake8")

    return {
        "python": {
            "installed": py_ok,
            "version": sys.version.split()[0],
            "static_analysis": bool(flake8) or True,
            "execution": py_ok,
            "notes": "AST + flake8" if flake8 else "AST (flake8 not on PATH)",
        },
        "java": {
            "installed": bool(javac and java),
            "version": _probe_version(java, "--version") if java else None,
            "static_analysis": bool(javac),
            "execution": bool(javac and java),
            "notes": "javac -Xlint:all + java -Xmx128m" if (javac and java) else "JDK missing",
        },
        "c": {
            "installed": bool(gcc),
            "version": _probe_version(gcc) if gcc else None,
            "static_analysis": bool(gcc),
            "execution": bool(gcc),
            "notes": "gcc detected" if gcc else "gcc not installed",
        },
        "cpp": {
            "installed": bool(gpp),
            "version": _probe_version(gpp) if gpp else None,
            "static_analysis": bool(gpp),
            "execution": bool(gpp),
            "notes": "g++ detected" if gpp else "g++ not installed",
        },
        "javascript": {
            "installed": bool(node),
            "version": _probe_version(node) if node else None,
            "static_analysis": bool(node),
            "execution": bool(node),
            "notes": "node detected" if node else "node not installed",
        },
        "typescript": {
            "installed": bool(tsc),
            "version": _probe_version(tsc) if tsc else None,
            "static_analysis": bool(tsc),
            "execution": bool(tsc),
            "notes": "tsc detected" if tsc else "Degraded: static symbol scan only (tsc not installed)",
        },
    }
