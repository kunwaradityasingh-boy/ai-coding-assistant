from src.analysis.java_evidence_builder import build_java_evidence


def test_build_java_evidence_success():
    def fake_runner(code):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "Hello World\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }
    evidence = build_java_evidence("public class Main { }", runner=fake_runner)
    assert evidence.syntax_valid is True
    assert evidence.runtime_error is None
    assert evidence.runtime_result["stdout"] == "Hello World\n"
    assert evidence.language == "java"


def test_build_java_evidence_compilation_error():
    def fake_runner(code):
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": "Main.java:4: error: cannot find symbol\n  symbol: variable y\n",
            "timed_out": False,
            "infrastructure_error": False,
            "is_compilation_error": True,
        }
    evidence = build_java_evidence("public class Main { }", runner=fake_runner)
    assert evidence.syntax_valid is False
    assert evidence.syntax_error["type"] == "CompilationError"
    assert evidence.syntax_error["line"] == 4
    assert evidence.runtime_result is None
    assert evidence.language == "java"


def test_build_java_evidence_runtime_error():
    def fake_runner(code):
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": (
                'Exception in thread "main" java.lang.ArithmeticException: / by zero\n'
                '\tat Main.main(Main.java:6)\n'
            ),
            "timed_out": False,
            "infrastructure_error": False,
            "is_compilation_error": False,
        }
    evidence = build_java_evidence("public class Main { }", runner=fake_runner)
    assert evidence.syntax_valid is True
    assert evidence.runtime_error is not None
    assert evidence.runtime_error["type"] == "ArithmeticException"
    assert evidence.runtime_error["line"] == 6
    assert evidence.language == "java"


def test_build_java_evidence_timeout():
    def fake_runner(code):
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "Execution timed out.",
            "timed_out": True,
            "infrastructure_error": False,
        }
    evidence = build_java_evidence("public class Main { }", runner=fake_runner)
    assert evidence.syntax_valid is True
    assert evidence.runtime_error["type"] == "ExecutionTimeout"
    assert evidence.language == "java"


def test_build_java_evidence_sandbox_unavailable():
    def fake_runner(code):
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "Cannot connect to the Docker daemon",
            "timed_out": False,
            "infrastructure_error": True,
        }
    evidence = build_java_evidence("public class Main { }", runner=fake_runner)
    assert evidence.syntax_valid is False
    assert evidence.syntax_error["type"] == "SandboxUnavailable"
    assert evidence.runtime_error["type"] == "SandboxUnavailable"
    assert evidence.language == "java"
