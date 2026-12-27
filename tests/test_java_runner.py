import shutil
import subprocess

from src.runtime.java_runner import extract_class_name, run_java_code


def test_extract_class_name():
    assert extract_class_name("public class Calculator { }") == "Calculator"
    assert extract_class_name("class Solution { }") == "Solution"
    assert extract_class_name("System.out.println(1);") == "Main"


def test_extract_class_name_ignores_comments_and_strings():
    sample = (
        '// public class Fake\n'
        '/* class AlsoFake */\n'
        'String x = "public class InStr";\n'
        'public class RealMain {}'
    )
    assert extract_class_name(sample) == "RealMain"


def test_run_java_code_success(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")

    def fake_subprocess_run(cmd, **kwargs):
        return subprocess.CompletedProcess(
            args=cmd,
            returncode=0,
            stdout="Hello Java\n" if "java" in cmd[0] and "javac" not in cmd[0] else "",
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
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")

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
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")

    def fake_subprocess_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=5)

    monkeypatch.setattr("subprocess.run", fake_subprocess_run)
    result = run_java_code("public class Main { while(true); }")

    assert result["success"] is False
    assert result["timed_out"] is True
    assert result["stderr"] == "Execution timed out."


def test_run_java_code_jdk_unavailable(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    result = run_java_code("public class Main { }")

    assert result["success"] is False
    assert result["infrastructure_error"] is True
    assert "not available" in result["stderr"].lower()
