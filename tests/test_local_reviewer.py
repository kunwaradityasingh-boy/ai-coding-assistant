from src.review.local_reviewer import LocalReviewer
from src.schemas.evidence import CodeEvidence


def test_local_reviewer_detects_runtime_error():
    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result={
            "success": False,
            "stdout": "",
            "stderr": "ZeroDivisionError: division by zero",
            "return_code": 1,
            "timed_out": False,
        },
        runtime_error={
            "type": "ZeroDivisionError",
            "message": "division by zero",
            "line": 3,
        },
    )
    reviewer = LocalReviewer()

    result = reviewer.review(evidence)

    assert len(result.issues) > 0
    assert any(issue.category == "runtime" for issue in result.issues)

    runtime_issue = next(
        issue for issue in result.issues
        if issue.category == "runtime"
    )

    assert runtime_issue.line == 3
    assert "ZeroDivisionError" in runtime_issue.message
    assert "division by zero" in runtime_issue.message


def test_local_reviewer_accepts_working_code():
    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result={
            "success": True,
            "stdout": "10\n",
            "stderr": "",
            "return_code": 0,
            "timed_out": False,
        },
        runtime_error=None,
    )
    reviewer = LocalReviewer()

    result = reviewer.review(evidence)

    assert result.issues == []
    assert "successfully" in result.positive_points[-1]


def test_local_reviewer_handles_sandbox_unavailable():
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
    reviewer = LocalReviewer()

    result = reviewer.review(evidence)

    assert len(result.issues) == 1
    issue = result.issues[0]

    # Must be categorized as system/infrastructure, not student runtime error
    assert issue.category == "system"
    assert issue.line is None
    assert "sandbox is currently unavailable" in issue.message.lower()

    # Must not blame or recommend modifying student code
    assert issue.suggestion is not None
    assert "not a problem with your code" in issue.suggestion.lower()
    assert "check the reported line" not in issue.suggestion.lower()
    assert not any(i.category == "runtime" for i in result.issues)


def test_local_reviewer_python_syntax_valid_positive_point():
    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result={"success": True, "stdout": "ok", "stderr": "", "return_code": 0, "timed_out": False},
        runtime_error=None,
        language="python",
    )
    result = LocalReviewer().review(evidence)
    assert "The Python code has valid syntax." in result.positive_points
    assert not any("Java" in p for p in result.positive_points)


def test_local_reviewer_java_compilation_success_positive_point():
    evidence = CodeEvidence(
        syntax_valid=True,
        static_issues=[],
        runtime_result={"success": True, "stdout": "ok", "stderr": "", "return_code": 0, "timed_out": False},
        runtime_error=None,
        language="java",
    )
    result = LocalReviewer().review(evidence)
    assert "The Java code compiled successfully." in result.positive_points
    assert not any("Python" in p for p in result.positive_points)


def test_local_reviewer_java_compilation_error():
    evidence = CodeEvidence(
        syntax_valid=False,
        syntax_error={"type": "CompilationError", "message": "error: ';' expected", "line": 3, "column": 5},
        static_issues=[],
        runtime_result=None,
        runtime_error=None,
        language="java",
    )
    result = LocalReviewer().review(evidence)
    assert result.summary == "The code contains a compilation error."
    assert len(result.issues) == 1
    assert "Java compilation error" in result.issues[0].suggestion
    assert result.issues[0].line == 3
