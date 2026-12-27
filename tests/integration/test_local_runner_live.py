"""Docker-free live integration tests for local Python execution runner."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from src.runtime.python_runner import MAX_OUTPUT_CHARS, run_python_code


def test_python_local_success():
    res = run_python_code("print('LOCAL_PY_OK')")
    assert res["success"] is True
    assert res["return_code"] == 0
    assert res["stdout"].strip() == "LOCAL_PY_OK"
    assert res["stderr"] == ""
    assert res["timed_out"] is False
    assert res["infrastructure_error"] is False


def test_python_local_empty_output():
    res = run_python_code("x = 1 + 2")
    assert res["success"] is True
    assert res["return_code"] == 0
    assert res["stdout"] == ""
    assert res["stderr"] == ""


def test_python_local_unicode_output():
    res = run_python_code("print('Namaste — नमस्ते 🚀')")
    assert res["success"] is True
    assert "नमस्ते" in res["stdout"]
    assert "🚀" in res["stdout"]


def test_python_local_nonzero_exit_and_stderr():
    code = (
        "import sys\n"
        "sys.stderr.write('boom_err\\n')\n"
        "sys.exit(7)\n"
    )
    res = run_python_code(code)
    assert res["success"] is False
    assert res["return_code"] == 7
    assert "boom_err" in res["stderr"]
    assert res["timed_out"] is False


def test_python_local_timeout_terminates_child():
    start = time.monotonic()
    res = run_python_code("import time\ntime.sleep(30)\n", timeout=1)
    elapsed = time.monotonic() - start
    assert res["success"] is False
    assert res["timed_out"] is True
    assert res["return_code"] is None
    assert "timed out" in res["stderr"].lower()
    assert elapsed < 10.0


def test_python_local_grandchild_cleanup():
    """Verify spawned grandchild PID is terminated when parent times out."""
    with tempfile.TemporaryDirectory() as tmp:
        pid_file = Path(tmp) / "grandchild.pid"
        pid_str = str(pid_file).replace("\\", "\\\\")
        code = (
            "import subprocess, sys, time\n"
            f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            f"open('{pid_str}', 'w').write(str(p.pid))\n"
            "time.sleep(60)\n"
        )
        res = run_python_code(code, timeout=2)
        assert res["timed_out"] is True
        if not pid_file.exists():
            pytest.skip("Grandchild did not finish writing PID before timeout.")
        gc_pid = int(pid_file.read_text(encoding="utf-8").strip())
        # Give OS a brief moment to finish tearing down the process tree
        time.sleep(0.5)
        if os.name == "nt":
            check = subprocess.run(
                ["tasklist", "/FI", f"PID eq {gc_pid}", "/NH"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            assert str(gc_pid) not in check.stdout
        else:
            alive = True
            try:
                os.kill(gc_pid, 0)
            except ProcessLookupError:
                alive = False
            assert alive is False


def test_python_local_output_flood_bounded():
    code = "print('A' * 200000)\n"
    res = run_python_code(code, timeout=5)
    assert res["success"] is True
    assert "output truncated" in res["stdout"]
    assert len(res["stdout"]) <= MAX_OUTPUT_CHARS + 64


def test_python_local_tempdir_cleanup():
    res = run_python_code("import os; print(os.getcwd())")
    assert res["success"] is True
    cwd = res["stdout"].strip()
    assert cwd
    assert not Path(cwd).exists()


def test_python_local_missing_executable(monkeypatch):
    def fake_popen(*args, **kwargs):
        raise FileNotFoundError("python missing")

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    res = run_python_code("print(1)")
    assert res["success"] is False
    assert res["infrastructure_error"] is True
    assert "not available" in res["stderr"].lower()
