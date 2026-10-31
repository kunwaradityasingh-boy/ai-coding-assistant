from src.verification.java_verifier import JavaVerifier


def test_java_verifier_success():
    def fake_runner(code):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "Hello Fixed\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }
    verifier = JavaVerifier(runner=fake_runner)
    result = verifier.verify("public class Main { }", "public class Main { // fixed }")
    assert result.success is True
    assert result.syntax_valid is True
    assert result.runtime_success is True
    assert len(result.errors) == 0


def test_java_verifier_compilation_failure():
    def fake_runner(code):
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": "Main.java:2: error: ';' expected\n",
            "timed_out": False,
            "infrastructure_error": False,
            "is_compilation_error": True,
        }
    verifier = JavaVerifier(runner=fake_runner)
    result = verifier.verify("public class Main { }", "public class Main { bad code }")
    assert result.success is False
    assert result.syntax_valid is False
    assert result.runtime_success is False
    assert "Compilation error" in result.errors[0]


def test_java_verifier_runtime_failure():
    def fake_runner(code):
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": 'Exception in thread "main" java.lang.ArithmeticException: / by zero\n',
            "timed_out": False,
            "infrastructure_error": False,
            "is_compilation_error": False,
        }
    verifier = JavaVerifier(runner=fake_runner)
    result = verifier.verify("public class Main { }", "public class Main { // still broken }")
    assert result.success is False
    assert result.syntax_valid is True
    assert result.runtime_success is False
    assert "Runtime error" in result.errors[0]


def test_java_verifier_timeout():
    def fake_runner(code):
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "Execution timed out.",
            "timed_out": True,
            "infrastructure_error": False,
        }
    verifier = JavaVerifier(runner=fake_runner)
    result = verifier.verify("public class Main { }", "public class Main { while(true); }")
    assert result.success is False
    assert result.syntax_valid is True
    assert result.runtime_success is False
    assert "timed out" in result.errors[0].lower()
