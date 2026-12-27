import os
import re
import shutil
import subprocess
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

    Security note: local subprocess execution enforces timeout, heap cap
    (`-Xmx128m`), minimal environment variables, temp directory cleanup, and
    output truncation, but NOT OS/kernel container isolation. Intended for
    local/trusted educational environments.
    """
    class_name = extract_class_name(code)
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

    with tempfile.TemporaryDirectory() as temp_dir:
        source_file = Path(temp_dir) / f"{class_name}.java"
        source_file.write_text(code, encoding="utf-8")
        safe_env = _build_safe_env()

        try:
            compile_res = subprocess.run(
                [javac_bin, "-Xlint:all", str(source_file), "-d", temp_dir],
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=temp_dir,
                env=safe_env,
            )

            if compile_res.returncode != 0 or compile_only:
                is_compilation_error = (
                    compile_res.returncode != 0
                    and "error:" in compile_res.stderr.lower()
                )
                return {
                    "success": compile_res.returncode == 0,
                    "return_code": compile_res.returncode,
                    "stdout": _truncate_output(compile_res.stdout),
                    "stderr": _truncate_output(compile_res.stderr),
                    "timed_out": False,
                    "infrastructure_error": False,
                    "class_name": class_name,
                    "is_compilation_error": is_compilation_error,
                }

            run_res = subprocess.run(
                [java_bin, "-Xmx128m", "-cp", temp_dir, class_name],
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=temp_dir,
                env=safe_env,
            )

            return {
                "success": run_res.returncode == 0,
                "return_code": run_res.returncode,
                "stdout": _truncate_output(run_res.stdout),
                "stderr": _truncate_output(run_res.stderr),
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
