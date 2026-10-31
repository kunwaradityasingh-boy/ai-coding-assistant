from src.schemas.evidence import CodeEvidence
from src.tutor.local_tutor import LocalTutor


def test_local_tutor_explains_zero_division():

    tutor = LocalTutor()

    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result=None,
        runtime_error={
            "type": "ZeroDivisionError",
            "message": "division by zero",
            "line": 3,
        },
    )

    result = tutor.teach(
        code="""x = 10
y = 0
print(x / y)
""",
        evidence=evidence,
    )

    assert result.concept == "Division by zero"
    assert len(result.hints) == 3
    assert "zero" in result.explanation.lower()
    assert result.next_step


def test_local_tutor_handles_syntax_error():

    tutor = LocalTutor()

    evidence = CodeEvidence(
        syntax_valid=False,
        syntax_error={
            "type": "SyntaxError",
            "message": "invalid syntax",
            "line": 2,
            "column": 5,
        },
    )

    result = tutor.teach(
        code="x = 10\nif x\n",
        evidence=evidence,
    )

    assert result.concept == "Python syntax"
    assert len(result.hints) == 3
    assert result.next_step


def test_local_tutor_handles_sandbox_unavailable():

    tutor = LocalTutor()

    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result={
            "success": False,
            "stdout": "",
            "stderr": "Code execution sandbox is currently unavailable.",
            "return_code": None,
            "timed_out": False,
            "infrastructure_error": True,
        },
        runtime_error={
            "type": "SandboxUnavailable",
            "message": "Code execution sandbox is currently unavailable.",
            "line": None,
        },
    )

    result = tutor.teach(
        code="print('Hello world')",
        evidence=evidence,
    )

    assert result.concept == "Sandbox environment"
    assert "sandbox is currently unavailable" in result.explanation.lower()
    assert "not an error in your code" in result.explanation.lower()

    # Must not blame or suggest modifying student's code
    assert any("not need to modify your code" in h.lower() for h in result.hints)
    assert not any("reported line" in h.lower() for h in result.hints)
    assert result.next_step is not None
    assert "retry" in result.next_step.lower()
