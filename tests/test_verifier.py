from src.runtime.python_runner import run_python_code
from src.verification.verifier import Verifier


def test_verifier_defaults_to_run_python_code():
    verifier = Verifier()
    assert verifier.runner is run_python_code


def test_verifier_accepts_working_code():
    def fake_runner(_):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "10\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }
    verifier = Verifier(runner=fake_runner)

    code = """x = 10
print(x)
"""

    result = verifier.verify(
        original_code=code,
        fixed_code=code,
    )

    assert result.success is True
    assert result.syntax_valid is True
    assert result.runtime_success is True
    assert result.errors == []


def test_verifier_rejects_syntax_error():
    runner_called = False

    def fake_runner(_):
        nonlocal runner_called
        runner_called = True
        return {
            "success": True,
            "return_code": 0,
            "stdout": "",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }

    verifier = Verifier(runner=fake_runner)

    code = """x = 10
if x
"""

    result = verifier.verify(
        original_code=code,
        fixed_code=code,
    )

    assert result.success is False
    assert result.syntax_valid is False
    assert result.runtime_success is None
    assert len(result.errors) > 0
    assert runner_called is False


def test_verifier_rejects_runtime_error():
    def fake_runner(_):
        return {
            "success": False,
            "return_code": 1,
            "stdout": "",
            "stderr": "ZeroDivisionError: division by zero",
            "timed_out": False,
            "infrastructure_error": False,
        }
    verifier = Verifier(runner=fake_runner)

    code = """x = 10
y = 0
print(x / y)
"""

    result = verifier.verify(
        original_code=code,
        fixed_code=code,
    )

    assert result.success is False
    assert result.syntax_valid is True
    assert result.runtime_success is False
    assert len(result.errors) > 0


def test_verifier_rejects_timeout():
    def fake_runner(_):
        return {
            "success": False,
            "return_code": -1,
            "stdout": "",
            "stderr": "",
            "timed_out": True,
            "infrastructure_error": False,
        }
    verifier = Verifier(runner=fake_runner)

    code = """while True:
    pass
"""

    result = verifier.verify(
        original_code=code,
        fixed_code=code,
    )

    assert result.success is False
    assert result.syntax_valid is True
    assert result.runtime_success is False
    assert "Execution timed out." in result.errors


def test_verifier_rejects_semantically_wrong_zero_division_fix():
    def fake_runner(_):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "Cannot divide by zero.\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }
    verifier = Verifier(runner=fake_runner)

    original_code = """a = 100
b = 0
print(a / b)
"""

    wrong_fixed_code = """a = 100
b = 0
print("Cannot divide by zero.")
"""

    result = verifier.verify(
        original_code=original_code,
        fixed_code=wrong_fixed_code,
    )

    assert result.success is False
    assert result.syntax_valid is True
    assert result.runtime_success is True
    assert len(result.errors) > 0


def test_verifier_accepts_verified_zero_division_fix():
    def fake_runner(_):
        return {
            "success": True,
            "return_code": 0,
            "stdout": "Cannot divide by zero.\n",
            "stderr": "",
            "timed_out": False,
            "infrastructure_error": False,
        }
    verifier = Verifier(runner=fake_runner)

    original_code = """a = 100
b = 0
print(a / b)
"""

    fixed_code = """a = 100
b = 0

if b != 0:
    print(a / b)
else:
    print("Cannot divide by zero.")
"""

    result = verifier.verify(
        original_code=original_code,
        fixed_code=fixed_code,
    )

    assert result.success is True
    assert result.syntax_valid is True
    assert result.runtime_success is True
    assert result.errors == []
    assert (
        "zero-division protection"
        in " ".join(result.details).lower()
    )
