from src.analysis.evidence_builder import build_code_evidence


def test_build_evidence_for_valid_code():
    code = "x = 10"

    def fake_runner(_):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }

    evidence = build_code_evidence(code, runner=fake_runner)

    assert evidence.syntax_valid is True
    assert evidence.ast_tree is not None
    assert evidence.syntax_error is None


def test_build_evidence_for_invalid_code():
    code = "x ="

    evidence = build_code_evidence(code)

    assert evidence.syntax_valid is False
    assert evidence.ast_tree is None
    assert evidence.syntax_error["type"] == "SyntaxError"


def test_build_evidence_includes_runtime_result():
    code = 'print("Hello")'

    def fake_runner(_):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "Hello\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }

    evidence = build_code_evidence(code, runner=fake_runner)

    assert evidence.syntax_valid is True
    assert evidence.runtime_result is not None
    assert evidence.runtime_result["success"] is True


def test_build_evidence_parses_runtime_error():
    code = """x = 10
y = 0
print(x / y)
"""

    def fake_runner(_):
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": (
                'Traceback (most recent call last):\n'
                '  File "/tmp/code.py", line 3, in <module>\n'
                '    print(x / y)\n'
                'ZeroDivisionError: division by zero\n'
            ),
            "timed_out": False,
            "infrastructure_error": False,
        }

    evidence = build_code_evidence(code, runner=fake_runner)

    assert evidence.runtime_error is not None
    assert evidence.runtime_error["type"] == "ZeroDivisionError"
    assert evidence.runtime_error["message"] == "division by zero"
    assert evidence.runtime_error["line"] == 3


def test_build_evidence_handles_timeout():
    code = "while True: pass"

    def fake_runner(_):
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "Execution timed out.",
            "timed_out": True,
            "infrastructure_error": False,
        }

    evidence = build_code_evidence(code, runner=fake_runner)

    assert evidence.runtime_error is not None
    assert evidence.runtime_error["type"] == "ExecutionTimeout"
    assert evidence.runtime_error["message"] == "Execution timed out."
    assert evidence.runtime_error["line"] is None


def test_build_evidence_handles_infrastructure_error():
    code = "print(1)"

    def fake_runner(_):
        return {
            "success": False,
            "return_code": None,
            "stdout": "",
            "stderr": "Code execution sandbox is currently unavailable.",
            "timed_out": False,
            "infrastructure_error": True,
        }

    evidence = build_code_evidence(code, runner=fake_runner)

    assert evidence.runtime_error is not None
    assert evidence.runtime_error["type"] == "SandboxUnavailable"
    assert evidence.runtime_error["message"] == (
        "Code execution sandbox is currently unavailable."
    )
    assert evidence.runtime_error["line"] is None
