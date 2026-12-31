import os
import subprocess
import sys
import tempfile
from pathlib import Path

from src.runtime.isolation import check_execution_allowed
from src.runtime.process_utils import (
    MAX_OUTPUT_CHARS,
    _truncate_output,
    run_managed_process,
)

__all__ = ["MAX_OUTPUT_CHARS", "_truncate_output", "run_python_code"]


def _build_safe_env() -> dict[str, str]:
    """Minimal environment for local isolated Python execution."""
    allowed = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL")
    env = {k: os.environ[k] for k in allowed if k in os.environ}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONNOUSERSITE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return env


def run_python_code(code: str, timeout: int = 3):
    """Execute Python code locally using isolated mode (`-I`) without Docker.

    Protections enforced:
    - Isolated interpreter mode (`-I`) and `PYTHONNOUSERSITE=1`.
    - Minimal allowlisted environment variables.
    - Temporary working directory with locked-file-safe cleanup.
    - Wall-clock timeout with full process-tree termination on expiry.
    - Concurrent bounded stdout/stderr capture (64 KB per stream) during run.

    Security limitation: this is NOT an OS/kernel-level security sandbox.
    Executed code can still access user-readable files, open network sockets,
    and allocate memory without a hard OS ceiling. Intended for local,
    trusted, or educational use only.
    """
    allowed, reason = check_execution_allowed()
    if not allowed:
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": reason or "Execution blocked by isolation policy.",
            "timed_out": False,
            "infrastructure_error": True,
        }

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        file_path = Path(temp_dir) / "code.py"
        file_path.write_text(code, encoding="utf-8")

        cmd = [
            sys.executable,
            "-I",
            "-X",
            "utf8",
            str(file_path),
        ]

        try:
            return_code, stdout, stderr, timed_out = run_managed_process(
                cmd,
                timeout=timeout,
                cwd=temp_dir,
                env=_build_safe_env(),
                max_output_chars=MAX_OUTPUT_CHARS,
            )

            if timed_out:
                return {
                    "success": False,
                    "return_code": None,
                    "stdout": "",
                    "stderr": "Execution timed out.",
                    "timed_out": True,
                    "infrastructure_error": False,
                }

            return {
                "success": return_code == 0,
                "return_code": return_code,
                "stdout": stdout,
                "stderr": stderr,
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
