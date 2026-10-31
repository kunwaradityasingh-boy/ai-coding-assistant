from src.fixer.java_fixer import JavaFixer
from src.schemas.evidence import CodeEvidence


def test_java_fixer_division_by_zero():
    code = """public class Main {
    public static void main(String[] args) {
        int x = 10;
        int y = 0;
        System.out.println(x / y);
    }
}
"""
    evidence = CodeEvidence(
        syntax_valid=True,
        runtime_error={
            "type": "ArithmeticException",
            "message": "/ by zero",
            "line": 5,
        },
        language="java",
    )

    fixer = JavaFixer()
    result = fixer.fix(code, evidence)

    assert result.success is True
    assert result.fixed_code is not None
    assert "if (y != 0)" in result.fixed_code
    assert 'System.out.println("Cannot divide by zero.");' in result.fixed_code
    assert len(result.changes) == 1


def test_java_fixer_no_runtime_error():
    evidence = CodeEvidence(
        syntax_valid=True,
        runtime_error=None,
        language="java",
    )
    fixer = JavaFixer()
    result = fixer.fix("public class Main { }", evidence)
    assert result.success is False
    assert result.fixed_code is None


def test_java_fixer_unsupported_error():
    evidence = CodeEvidence(
        syntax_valid=True,
        runtime_error={
            "type": "NullPointerException",
            "message": "null",
            "line": 3,
        },
        language="java",
    )
    fixer = JavaFixer()
    result = fixer.fix("public class Main { }", evidence)
    assert result.success is False
    assert result.fixed_code is None
