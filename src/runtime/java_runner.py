import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from src.runtime.isolation import check_execution_allowed
from src.runtime.process_utils import (
    MAX_OUTPUT_CHARS,
    _truncate_output,
    run_managed_process,
)

__all__ = [
    "MAX_OUTPUT_CHARS",
    "_truncate_output",
    "extract_class_name",
    "run_java_code",
]


def _build_safe_env() -> dict[str, str]:
    """Minimal environment for local Java compilation and execution."""
    allowed = ("PATH", "JAVA_HOME", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "LANG", "LC_ALL")
    return {k: os.environ[k] for k in allowed if k in os.environ}


def _strip_comments_and_strings(code: str) -> str:
    """Remove Java comments and string/char literals before regex scanning."""
    pattern = re.compile(
        r"//[^\n]*|/\*[\s\S]*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'"
    )
    return pattern.sub(" ", code)


def extract_class_name(code: str) -> str:
    """Extract public class name or first class name from Java code.

    Defaults to 'Main' if no explicit class declaration is found.
    Ignores comments and string/char literals.
    """
    cleaned = _strip_comments_and_strings(code)
    public_match = re.search(r"\bpublic\s+class\s+([A-Za-z0-9_]+)", cleaned)
    if public_match:
        return public_match.group(1)

    class_match = re.search(r"\bclass\s+([A-Za-z0-9_]+)", cleaned)
    if class_match:
        return class_match.group(1)

    return "Main"


def run_java_code(
    code: str,
    timeout: int = 10,
    compile_only: bool = False,
):
    """Compile and execute Java code locally using javac/java without Docker.

    Protections enforced:
    - Minimal allowlisted environment variables.
    - Temporary working directory with locked-file-safe cleanup.
    - JVM heap cap (`-Xmx128m`) — note: does NOT cap native/off-heap memory
      or CPU usage.
    - Wall-clock timeout with full process-tree termination on expiry.
    - Concurrent bounded stdout/stderr capture (64 KB per stream) during run.

    Security limitation: this is NOT an OS/kernel-level security sandbox.
    Executed code can still access user-readable files and open network
    sockets. Intended for local, trusted, or educational use only.
    """
    class_name = extract_class_name(code)
    allowed, reason = check_execution_allowed()
    if not allowed:
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": reason or "Execution blocked by isolation policy.",
            "timed_out": False,
            "infrastructure_error": True,
            "class_name": class_name,
            "is_compilation_error": False,
        }

    javac_bin = shutil.which("javac")
    java_bin = shutil.which("java")

    if not javac_bin or (not compile_only and not java_bin):
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "Local Java JDK (javac/java) is not available.",
            "timed_out": False,
            "infrastructure_error": True,
            "class_name": class_name,
            "is_compilation_error": False,
        }

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp_dir:
        source_file = Path(temp_dir) / f"{class_name}.java"
        source_file.write_text(code, encoding="utf-8")
        safe_env = _build_safe_env()

        try:
            comp_rc, comp_out, comp_err, comp_timed_out = run_managed_process(
                [javac_bin, "-Xlint:all", str(source_file), "-d", temp_dir],
                timeout=timeout,
                cwd=temp_dir,
                env=safe_env,
                max_output_chars=MAX_OUTPUT_CHARS,
            )

            if comp_timed_out:
                return {
                    "success": False,
                    "return_code": None,
                    "stdout": "",
                    "stderr": "Execution timed out.",
                    "timed_out": True,
                    "infrastructure_error": False,
                    "class_name": class_name,
                    "is_compilation_error": False,
                }

            if comp_rc != 0 or compile_only:
                is_compilation_error = (
                    comp_rc != 0 and "error:" in comp_err.lower()
                )
                return {
                    "success": comp_rc == 0,
                    "return_code": comp_rc,
                    "stdout": comp_out,
                    "stderr": comp_err,
                    "timed_out": False,
                    "infrastructure_error": False,
                    "class_name": class_name,
                    "is_compilation_error": is_compilation_error,
                }

            run_rc, run_out, run_err, run_timed_out = run_managed_process(
                [java_bin, "-Xmx128m", "-cp", temp_dir, class_name],
                timeout=timeout,
                cwd=temp_dir,
                env=safe_env,
                max_output_chars=MAX_OUTPUT_CHARS,
            )

            if run_timed_out:
                return {
                    "success": False,
                    "return_code": None,
                    "stdout": "",
                    "stderr": "Execution timed out.",
                    "timed_out": True,
                    "infrastructure_error": False,
                    "class_name": class_name,
                    "is_compilation_error": False,
                }

            return {
                "success": run_rc == 0,
                "return_code": run_rc,
                "stdout": run_out,
                "stderr": run_err,
                "timed_out": False,
                "infrastructure_error": False,
                "class_name": class_name,
                "is_compilation_error": False,
            }

        except subprocess.TimeoutExpired:
            return {
                "success": False,
                "return_code": None,
                "stdout": "",
                "stderr": "Execution timed out.",
                "timed_out": True,
                "infrastructure_error": False,
                "class_name": class_name,
                "is_compilation_error": False,
            }

        except FileNotFoundError:
            return {
                "success": False,
                "return_code": None,
                "stdout": "",
                "stderr": "Local Java JDK (javac/java) is not available.",
                "timed_out": False,
                "infrastructure_error": True,
                "class_name": class_name,
                "is_compilation_error": False,
            }
