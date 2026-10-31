import subprocess

from src.runtime.python_runner import (
    _is_docker_infrastructure_error,
    run_python_code,
)


def test_is_docker_infrastructure_error_detects_known_markers():
    markers = [
        "failed to connect to the docker API",
        "is the docker daemon running",
        "Cannot connect to the Docker daemon",
        "error during connect",
        "Error: Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?",
        "Unable to find image 'python:3.11-alpine' locally",
        "docker: Error response from daemon: pull access denied",
        "repository does not exist or may require 'docker login'",
    ]
    for marker in markers:
        assert _is_docker_infrastructure_error(marker) is True


def test_is_docker_infrastructure_error_ignores_python_runtime_errors():
    python_errors = [
        "ZeroDivisionError: division by zero",
        "SyntaxError: invalid syntax",
        "NameError: name 'x' is not defined",
        "ValueError: invalid literal for int()",
        "Traceback (most recent call last):\n  File 'code.py', line 1, in <module>",
    ]
    for err in python_errors:
        assert _is_docker_infrastructure_error(err) is False


def test_run_python_code_detects_docker_daemon_offline(monkeypatch):
    def fake_subprocess_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=1,
            stdout="",
            stderr="Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?",
        )

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    result = run_python_code("print('hello')")

    assert result["success"] is False
    assert result["return_code"] is None
    assert result["stdout"] == ""
    assert result["stderr"] == "Code execution sandbox is currently unavailable."
    assert result["timed_out"] is False
    assert result["infrastructure_error"] is True


def test_run_python_code_handles_missing_docker_executable(monkeypatch):
    def fake_subprocess_run(*args, **kwargs):
        raise FileNotFoundError("docker executable not found")

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    result = run_python_code("print('hello')")

    assert result["success"] is False
    assert result["return_code"] is None
    assert result["stdout"] == ""
    assert result["stderr"] == "Docker is not available."
    assert result["timed_out"] is False
    assert result["infrastructure_error"] is True


def test_run_python_code_handles_subprocess_timeout(monkeypatch):
    def fake_subprocess_run(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd=args[0], timeout=3)

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    result = run_python_code("while True: pass")

    assert result["success"] is False
    assert result["return_code"] is None
    assert result["stdout"] == ""
    assert result["stderr"] == "Execution timed out."
    assert result["timed_out"] is True
    assert result["infrastructure_error"] is False


def test_run_python_code_detects_image_pull_failure(monkeypatch):
    def fake_subprocess_run(*args, **kwargs):
        return subprocess.CompletedProcess(
            args=args[0],
            returncode=125,
            stdout="",
            stderr=(
                "Unable to find image 'python@sha256:...' locally\n"
                "docker: Error response from daemon: pull access denied"
            ),
        )

    monkeypatch.setattr(subprocess, "run", fake_subprocess_run)

    result = run_python_code("print('hello')")

    assert result["success"] is False
    assert result["return_code"] is None
    assert result["stdout"] == ""
    assert result["stderr"] == "Code execution sandbox is currently unavailable."
    assert result["timed_out"] is False
    assert result["infrastructure_error"] is True
