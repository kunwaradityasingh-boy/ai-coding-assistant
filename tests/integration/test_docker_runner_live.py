import subprocess
import pytest

from src.runtime.python_runner import DOCKER_IMAGE, run_python_code


def is_docker_available() -> bool:
    try:
        proc = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            timeout=3,
        )
        return proc.returncode == 0
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not is_docker_available(),
    reason="Docker daemon is not available",
)


def test_live_docker_successful_execution():
    result = run_python_code('print("Hello")')

    assert result["success"] is True
    assert result["stdout"].strip() == "Hello"
    assert result["stderr"] == ""
    assert result["return_code"] == 0
    assert result["timed_out"] is False
    assert result["infrastructure_error"] is False


def test_live_docker_runtime_error():
    code = "x = 10\ny = 0\nprint(x / y)"

    result = run_python_code(code)

    assert result["success"] is False
    assert "ZeroDivisionError" in result["stderr"]
    assert result["return_code"] == 1
    assert result["timed_out"] is False
    assert result["infrastructure_error"] is False


def test_live_docker_timeout_enforcement():
    code = "while True: pass"

    result = run_python_code(code, timeout=1)

    assert result["success"] is False
    assert result["timed_out"] is True
    assert result["stderr"] == "Execution timed out."
    assert result["return_code"] is None
    assert result["infrastructure_error"] is False


def test_live_docker_network_isolation():
    code = """import socket
try:
    s = socket.create_connection(("8.8.8.8", 53), timeout=1)
    print("CONNECTED")
except OSError:
    print("NETWORK_BLOCKED")
"""

    result = run_python_code(code, timeout=3)

    assert result["success"] is True
    assert "NETWORK_BLOCKED" in result["stdout"]
    assert "CONNECTED" not in result["stdout"]


def test_live_docker_read_only_root_filesystem():
    code = """import os
try:
    with open("/etc/test.txt", "w") as f:
        f.write("fail")
    print("ROOT_WRITABLE")
except OSError:
    print("ROOT_READ_ONLY")

try:
    with open("/tmp/scratch.txt", "w") as f:
        f.write("ok")
    print("TMP_WRITABLE")
except OSError:
    print("TMP_FAILED")
"""

    result = run_python_code(code)

    assert result["success"] is True
    assert "ROOT_READ_ONLY" in result["stdout"]
    assert "TMP_WRITABLE" in result["stdout"]
    assert "ROOT_WRITABLE" not in result["stdout"]


def test_live_docker_non_root_execution():
    code = """import os
print(f"UID={os.getuid()}:GID={os.getgid()}")
"""

    result = run_python_code(code)

    assert result["success"] is True
    assert "UID=1000:GID=1000" in result["stdout"].strip()


def test_live_docker_memory_limit_behavior():
    code = """try:
    data = bytearray(256 * 1024 * 1024)
    print("ALLOCATED_256MB")
except MemoryError:
    print("PYTHON_MEMORY_ERROR")
"""

    result = run_python_code(code, timeout=3)

    assert "ALLOCATED_256MB" not in result["stdout"]


def test_live_docker_cgroup_memory_limit_enforcement():
    # Force memory allocation exceeding the cgroup limit to trigger kernel OOM killer
    code = """
chunks = []
for _ in range(40):
    chunks.append(bytearray(10 * 1024 * 1024))
print("ALLOCATED_400MB")
"""
    result = run_python_code(code, timeout=5)

    # Kernel OOM killer terminates the container with SIGKILL (signal 9 -> return code 137)
    assert result["success"] is False
    assert result["return_code"] == 137
    assert "ALLOCATED_400MB" not in result["stdout"]


def test_live_docker_container_cleanup():
    before = subprocess.run(
        [
            "docker", "ps", "-a", "-q",
            "--filter", f"ancestor={DOCKER_IMAGE}",
            "--filter", "status=exited",
        ],
        capture_output=True,
        text=True,
    ).stdout.strip().splitlines()

    result = run_python_code('print("cleanup_check")')

    after = subprocess.run(
        [
            "docker", "ps", "-a", "-q",
            "--filter", f"ancestor={DOCKER_IMAGE}",
            "--filter", "status=exited",
        ],
        capture_output=True,
        text=True,
    ).stdout.strip().splitlines()

    assert result["success"] is True
    assert len(after) <= len(before)
