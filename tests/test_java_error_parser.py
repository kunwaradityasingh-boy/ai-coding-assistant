from src.runtime.java_error_parser import (
    parse_java_compilation_error,
    parse_java_compiler_warnings,
    parse_java_runtime_error,
)


def test_parse_java_compilation_error():
    stderr = """Main.java:5: error: ';' expected
        int x = 10
                  ^
1 error
"""
    error = parse_java_compilation_error(stderr)
    assert error is not None
    assert error["type"] == "CompilationError"
    assert error["line"] == 5
    assert error["message"] == "';' expected"
    assert error["column"] == 19


def test_parse_java_compilation_error_empty():
    assert parse_java_compilation_error("") is None
    assert parse_java_compilation_error(None) is None


def test_parse_java_compiler_warnings():
    stderr = """Main.java:4: warning: [removal] Integer(int) in Integer has been deprecated
        Integer val = new Integer(5);
                      ^
1 warning
"""
    warnings = parse_java_compiler_warnings(stderr)
    assert len(warnings) == 1
    assert warnings[0]["line"] == 4
    assert "[removal]" in warnings[0]["message"]
    assert warnings[0]["category"] == "static-analysis"


def test_parse_java_runtime_error_arithmetic():
    stderr = (
        'Exception in thread "main" java.lang.ArithmeticException: / by zero\n'
        '    at Main.main(Main.java:6)\n'
    )
    error = parse_java_runtime_error(stderr)
    assert error is not None
    assert error["type"] == "ArithmeticException"
    assert error["message"] == "/ by zero"
    assert error["line"] == 6


def test_parse_java_runtime_error_null_pointer():
    stderr = (
        'Exception in thread "main" java.lang.NullPointerException: '
        'Cannot invoke "String.length()" because "s" is null\n'
        '    at Solution.test(Solution.java:12)\n'
        '    at Solution.main(Solution.java:4)\n'
    )
    error = parse_java_runtime_error(stderr)
    assert error is not None
    assert error["type"] == "NullPointerException"
    assert "Cannot invoke" in error["message"]
    assert error["line"] == 12


def test_parse_java_runtime_error_empty():
    assert parse_java_runtime_error("") is None
    assert parse_java_runtime_error(None) is None
