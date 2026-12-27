"""Docker-free live integration tests for local Java javac/java runner."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

import pytest

from src.runtime.java_runner import MAX_OUTPUT_CHARS, run_java_code

HAS_JDK = bool(shutil.which("javac") and shutil.which("java"))
skip_no_jdk = pytest.mark.skipif(not HAS_JDK, reason="Local javac/java JDK not installed")


@skip_no_jdk
def test_java_local_compile_and_execute():
    code = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        System.out.println(\"LOCAL_JAVA_OK\");\n"
        "    }\n"
        "}\n"
    )
    res = run_java_code(code)
    assert res["success"] is True
    assert res["return_code"] == 0
    assert "LOCAL_JAVA_OK" in res["stdout"]
    assert res["is_compilation_error"] is False
    assert res["timed_out"] is False


@skip_no_jdk
def test_java_local_compilation_error():
    code = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        int x = 1\n"
        "    }\n"
        "}\n"
    )
    res = run_java_code(code)
    assert res["success"] is False
    assert res["is_compilation_error"] is True
    assert "error:" in res["stderr"].lower()


@skip_no_jdk
def test_java_local_empty_output():
    code = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        int a = 2 + 2;\n"
        "    }\n"
        "}\n"
    )
    res = run_java_code(code)
    assert res["success"] is True
    assert res["stdout"] == ""


@skip_no_jdk
def test_java_local_unicode_output():
    code = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        System.out.println(\"Namaste - \\u0928\\u092E\\u0938\\u094D\\u0924\\u0947\");\n"
        "    }\n"
        "}\n"
    )
    res = run_java_code(code)
    assert res["success"] is True
    assert "Namaste" in res["stdout"]


@skip_no_jdk
def test_java_local_nonzero_exit_and_stderr():
    code = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        System.err.println(\"java_boom_err\");\n"
        "        System.exit(5);\n"
        "    }\n"
        "}\n"
    )
    res = run_java_code(code)
    assert res["success"] is False
    assert res["return_code"] == 5
    assert "java_boom_err" in res["stderr"]


@skip_no_jdk
def test_java_local_timeout():
    code = (
        "public class Main {\n"
        "    public static void main(String[] args) throws Exception {\n"
        "        Thread.sleep(30000);\n"
        "    }\n"
        "}\n"
    )
    start = time.monotonic()
    res = run_java_code(code, timeout=2)
    elapsed = time.monotonic() - start
    assert res["success"] is False
    assert res["timed_out"] is True
    assert res["return_code"] is None
    assert "timed out" in res["stderr"].lower()
    assert elapsed < 12.0


@skip_no_jdk
def test_java_local_output_flood_bounded():
    code = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        StringBuilder sb = new StringBuilder();\n"
        "        for (int i = 0; i < 100000; i++) sb.append('B');\n"
        "        System.out.println(sb.toString());\n"
        "    }\n"
        "}\n"
    )
    res = run_java_code(code, timeout=10)
    assert res["success"] is True
    assert "output truncated" in res["stdout"]
    assert len(res["stdout"]) <= MAX_OUTPUT_CHARS + 64


@skip_no_jdk
def test_java_local_tempdir_cleanup():
    code = (
        "public class Main {\n"
        "    public static void main(String[] args) {\n"
        "        System.out.println(System.getProperty(\"user.dir\"));\n"
        "    }\n"
        "}\n"
    )
    res = run_java_code(code)
    assert res["success"] is True
    cwd = res["stdout"].strip()
    assert cwd
    assert not Path(cwd).exists()


def test_java_local_missing_jdk(monkeypatch):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    res = run_java_code("public class Main {}")
    assert res["success"] is False
    assert res["infrastructure_error"] is True
    assert "not available" in res["stderr"].lower()
