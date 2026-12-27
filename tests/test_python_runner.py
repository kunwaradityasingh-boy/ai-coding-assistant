import subprocess

from src.runtime import python_runner
from src.runtime.python_runner import _truncate_output, run_python_code


def test_run_python_code_success_real():
    result = run_python_code("print('hello local')")
    assert result["success"] is True
    assert result["return_code"] == 0
    assert result["stdout"].strip() == "hello local"
    assert result["timed_out"] is False
    assert result["infrastructure_error"] is False


def test_run_python_code_runtime_error_real():
    result = run_python_code("x = 1 / 0")
    assert result["success"] is False
    assert result["return_code"] != 0
    assert "ZeroDivisionError" in result["stderr"]
    assert result["infrastructure_error"] is False


def test_run_python_code_uses_isolated_mode(monkeypatch):
    captured = {}

    def fake_run_managed(cmd, **kwargs):
        captured["cmd"] = list(cmd)
        captured["env"] = kwargs.get("env", {})
        return 0, "ok\n", "", False

    monkeypatch.setattr(python_runner, "run_managed_process", fake_run_managed)
    result = run_python_code("print('ok')")

    assert result["success"] is True
    assert "-I" in captured["cmd"]
    assert captured["env"].get("PYTHONNOUSERSITE") == "1"
    assert captured["env"].get("PYTHONUTF8") == "1"


def test_run_python_code_handles_missing_python_executable(monkeypatch):
    def fake_popen(*args, **kwargs):
        raise FileNotFoundError("python executable not found")

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    result = run_python_code("print('hello')")

    assert result["success"] is False
    assert result["return_code"] is None
    assert "not available" in result["stderr"].lower()
    assert result["timed_out"] is False
    assert result["infrastructure_error"] is True


def test_run_python_code_handles_subprocess_timeout(monkeypatch):
    def fake_run_managed(cmd, **kwargs):
        return None, "", "Execution timed out.", True

    monkeypatch.setattr(python_runner, "run_managed_process", fake_run_managed)
    result = run_python_code("while True: pass")

    assert result["success"] is False
    assert result["return_code"] is None
    assert result["stderr"] == "Execution timed out."
    assert result["timed_out"] is True
    assert result["infrastructure_error"] is False


def test_truncate_output():
    long_text = "a" * 100
    truncated = _truncate_output(long_text, limit=20)
    assert truncated.startswith("a" * 20)
    assert "truncated" in truncated
