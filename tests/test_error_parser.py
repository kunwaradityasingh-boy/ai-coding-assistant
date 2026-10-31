from src.runtime.error_parser import parse_runtime_error


def test_parse_zero_division_error():
    stderr = """Traceback (most recent call last):
  File "C:\\temp\\code.py", line 3, in <module>
    print(x / y)
ZeroDivisionError: division by zero
"""

    error = parse_runtime_error(stderr)

    assert error["type"] == "ZeroDivisionError"
    assert error["message"] == "division by zero"
    assert error["line"] == 3


def test_parse_generic_exception():
    stderr = """Traceback (most recent call last):
  File "/tmp/code.py", line 12, in <module>
    raise Exception("Application failure occurred")
Exception: Application failure occurred
"""
    error = parse_runtime_error(stderr)
    assert error["type"] == "Exception"
    assert error["message"] == "Application failure occurred"
    assert error["line"] == 12


def test_parse_empty_message_error():
    stderr = """Traceback (most recent call last):
  File "/tmp/code.py", line 7, in <module>
    raise ValueError()
ValueError
"""
    error = parse_runtime_error(stderr)
    assert error["type"] == "ValueError"
    assert error["message"] == ""
    assert error["line"] == 7


def test_parse_stop_iteration():
    stderr = """Traceback (most recent call last):
  File "/tmp/code.py", line 4, in <module>
    next(iter([]))
StopIteration
"""
    error = parse_runtime_error(stderr)
    assert error["type"] == "StopIteration"
    assert error["line"] == 4


def test_parse_empty_or_none_stderr():
    assert parse_runtime_error("") == {"type": None, "message": None, "line": None}
    assert parse_runtime_error(None) == {"type": None, "message": None, "line": None}
