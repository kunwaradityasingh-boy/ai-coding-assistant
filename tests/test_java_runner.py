import subprocess
from src.runtime.java_runner import (
    _is_docker_infrastructure_error,
    extract_class_name,
    run_java_code,
)


def test_extract_class_name():
    assert extract_class_name("public class Calculator { }") == "Calculator"
    assert extract_class_name("class Solution { }") == "Solution"
    assert extract_class_name("System.out.println(1);") == "Main"


def test_is_docker_infrastructure_error():
    assert _is_docker_infrastructure_error("Cannot connect to the Docker daemon") is True
    assert _is_docker_infrastructure_error("error during connect: connection refused") is True
    assert _is_docker_infrastructure_error("Unable to find image 'eclipse-temurin:17-jdk' locally") is True
    assert _is_docker_infrastructure_error("docker: Error response from daemon: pull access denied") is True
    assert _is_docker_infrastructure_error("Exception in thread 'main'") is False


def test_run_java_code_success(monkeypatch):
    def fake_subprocess_run(cmd, **kwargs):
        assert "docker" in cmd
        assert "eclipse-temurin:17-jdk" in cmd
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout="Hello Java\n",
            stderr="",
        )

    monkeypatch.setattr("subprocess.run", fake_subprocess_run)
    result = run_java_code("public class Main { }")

    assert result["success"] is True
    assert result["return_code"] == 0
    assert result["stdout"] == "Hello Java\n"
    assert result["timed_out"] is False
    assert result["infrastructure_error"] is False


def test_run_java_code_compilation_error(monkeypatch):
    def fake_subprocess_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=1,
            stdout="",
            stderr="Main.java:5: error: ';' expected\n",
        )

    monkeypatch.setattr("subprocess.run", fake_subprocess_run)
    result = run_java_code("public class Main { }")

    assert result["success"] is False
    assert result["return_code"] == 1
    assert result["is_compilation_error"] is True
    assert "error:" in result["stderr"]


def test_run_java_code_timeout(monkeypatch):
    def fake_subprocess_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=5)

    monkeypatch.setattr("subprocess.run", fake_subprocess_run)
    result = run_java_code("public class Main { while(true); }")

    assert result["success"] is False
    assert result["timed_out"] is True
    assert result["stderr"] == "Execution timed out."


def test_run_java_code_docker_unavailable(monkeypatch):
    def fake_subprocess_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=1,
            stdout="",
            stderr="Cannot connect to the Docker daemon",
        )

    monkeypatch.setattr("subprocess.run", fake_subprocess_run)
    result = run_java_code("public class Main { }")

    assert result["success"] is False
    assert result["infrastructure_error"] is True
    assert "sandbox is currently unavailable" in result["stderr"].lower()


def test_run_java_code_image_unavailable(monkeypatch):
    def fake_subprocess_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=125,
            stdout="",
            stderr=(
                "Unable to find image 'eclipse-temurin:17-jdk' locally\n"
                "docker: Error response from daemon: repository does not exist"
            ),
        )

    monkeypatch.setattr("subprocess.run", fake_subprocess_run)
    result = run_java_code("public class Main { }")

    assert result["success"] is False
    assert result["infrastructure_error"] is True
    assert "sandbox is currently unavailable" in result["stderr"].lower()
