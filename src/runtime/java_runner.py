import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

# Override via JAVA_DOCKER_IMAGE with a SHA256-pinned digest in production
# (e.g. eclipse-temurin@sha256:<digest>).
DOCKER_IMAGE = os.getenv("JAVA_DOCKER_IMAGE", "eclipse-temurin:17-jdk")


def _strip_comments_and_strings(code: str) -> str:
    """Remove Java comments and string/char literals before regex scanning."""
    pattern = re.compile(
        r"//[^\n]*|/\*[\s\S]*?\*/|\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'"
    )
    return pattern.sub(" ", code)


def _is_docker_infrastructure_error(stderr: str) -> bool:
    infrastructure_markers = [
        "failed to connect to the docker API",
        "is the docker daemon running",
        "Cannot connect to the Docker daemon",
        "error during connect",
        "unable to find image",
        "pull access denied",
        "repository does not exist",
    ]
    return any(
        marker.lower() in stderr.lower()
        for marker in infrastructure_markers
    )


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
    """Compile and execute Java code in an isolated Docker container.

    Uses OpenJDK 17 with strict security containment:
    - --network none
    - --read-only rootfs
    - --tmpfs /tmp:rw,exec,nosuid,size=64m (allows loading compiled bytecode)
    - --memory 256m (JVM overhead allowance)
    - --cpus 1
    - --pids-limit 64
    - --user 1000:1000 (non-root)
    - --cap-drop ALL
    - --security-opt no-new-privileges:true
    """
    class_name = extract_class_name(code)
    container_name = f"sandbox_java_{uuid.uuid4().hex[:12]}"

    with tempfile.TemporaryDirectory() as temp_dir:
        source_file = Path(temp_dir) / f"{class_name}.java"
        source_file.write_text(code, encoding="utf-8")
        container_source_path = f"/tmp/{class_name}.java"

        if compile_only:
            sh_cmd = f"javac -Xlint:all {container_source_path} -d /tmp"
        else:
            sh_cmd = (
                f"javac -Xlint:all {container_source_path} -d /tmp && "
                f"java -XX:MaxRAMPercentage=70.0 -Xmx128m -cp /tmp {class_name}"
            )

        cmd = [
            "docker",
            "run",
            "--rm",
            "--name",
            container_name,
            "--user",
            "1000:1000",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--network",
            "none",
            "--read-only",
            "--tmpfs",
            "/tmp:rw,exec,nosuid,size=64m",
            "--cpus",
            "1",
            "--memory",
            "256m",
            "--pids-limit",
            "64",
            "-v",
            f"{source_file}:{container_source_path}:ro",
            DOCKER_IMAGE,
            "sh",
            "-c",
            sh_cmd,
        ]

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
            )

            if _is_docker_infrastructure_error(result.stderr):
                return {
                    "success": False,
                    "return_code": None,
                    "stdout": "",
                    "stderr": "Code execution sandbox is currently unavailable.",
                    "timed_out": False,
                    "infrastructure_error": True,
                    "class_name": class_name,
                    "is_compilation_error": False,
                }

            # Determine if non-zero return code was from compilation vs runtime
            is_compilation_error = (
                result.returncode != 0
                and "error:" in result.stderr.lower()
                and "exception in thread" not in result.stderr.lower()
            )

            return {
                "success": result.returncode == 0,
                "return_code": result.returncode,
                "stdout": result.stdout,
                "stderr": result.stderr,
                "timed_out": False,
                "infrastructure_error": False,
                "class_name": class_name,
                "is_compilation_error": is_compilation_error,
            }

        except subprocess.TimeoutExpired:
            try:
                subprocess.run(
                    ["docker", "rm", "-f", container_name],
                    capture_output=True,
                    timeout=5,
                )
            except Exception:
                pass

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
                "stderr": "Code execution sandbox is currently unavailable.",
                "timed_out": False,
                "infrastructure_error": True,
                "class_name": class_name,
                "is_compilation_error": False,
            }
