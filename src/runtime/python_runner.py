import os
import subprocess
import sys
import tempfile
from pathlib import Path

MAX_OUTPUT_CHARS = 64 * 1024


def _truncate_output(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if not text:
        return ""
    if len(text) <= limit:
        return text
    return text[:limit] + "\n... [output truncated]"


def _build_safe_env() -> dict[str, str]:
    """Minimal environment for local isolated Python execution."""
    allowed = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    return env


def run_python_code(code: str, timeout: int = 3):
    """Execute Python code locally using isolated mode (`-I`) without Docker.

    Security note: local subprocess execution provides timeout, isolated import
    path (`-I`), minimal environment variables, temp directory cleanup, and
    output truncation, but NOT OS/kernel container isolation. Intended for
    local/trusted educational environments.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        file_path = Path(temp_dir) / "code.py"
        file_path.write_text(code, encoding="utf-8")

        cmd = [
            sys.executable,
            "-I",
            str(file_path),
        ]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=temp_dir,
                env=_build_safe_env(),
            )

            return {
                "success": result.returncode == 0,
                "return_code": result.returncode,
                "stdout": _truncate_output(result.stdout),
                "stderr": _truncate_output(result.stderr),
                "timed_out": False,
                "infrastructure_error": False,
            }

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "return_code": None,
                "stdout": "",
                "stderr": "Execution timed out.",
                "timed_out": True,
                "infrastructure_error": False,
            }

        except FileNotFoundError:
            return {
                "success": False,
                "return_code": None,
                "stdout": "",
                "stderr": "Local Python runtime is not available.",
                "timed_out": False,
                "infrastructure_error": True,
            }
