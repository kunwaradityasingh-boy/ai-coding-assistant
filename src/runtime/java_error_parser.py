import re


def parse_java_compilation_error(stderr: str) -> dict | None:
    """Parse javac compiler error output into structured error details.

    Example stderr:
    Main.java:5: error: ';' expected
            int x = 10
                      ^
    1 error
    """
    if not stderr:
        return None

    # Match: <filename>.java:<line>: error: <message>
    pattern = re.compile(
        r'(?:[\w/\\-]+\.java):(\d+):\s*error:\s*(.+)',
        re.MULTILINE,
    )
    match = pattern.search(stderr)
    if not match:
        # Fallback if javac outputs generic error without line number
        if "error:" in stderr.lower():
            return {
                "type": "CompilationError",
                "message": stderr.strip().splitlines()[0],
                "line": None,
                "column": None,
            }
        return None

    line_num = int(match.group(1))
    message = match.group(2).strip()

    # Attempt to locate column indicator caret (^)
    lines = stderr.splitlines()
    column = None
    for idx, line in enumerate(lines):
        if match.group(0) in line:
            # Look at subsequent lines for caret
            for lookahead in lines[idx + 1:idx + 4]:
                if "^" in lookahead:
                    column = lookahead.find("^") + 1
                    break
            break

    return {
        "type": "CompilationError",
        "message": message,
        "line": line_num,
        "column": column,
    }


def parse_java_compiler_warnings(stderr: str) -> list[dict]:
    """Parse javac -Xlint compiler warnings into static issues."""
    if not stderr:
        return []

    warnings = []
    pattern = re.compile(
        r'(?:[\w/\\-]+\.java):(\d+):\s*warning:\s*(.+)',
        re.MULTILINE,
    )

    for match in pattern.finditer(stderr):
        line_num = int(match.group(1))
        message = match.group(2).strip()
        warnings.append(
            {
                "line": line_num,
                "message": message,
                "category": "static-analysis",
            }
        )

    return warnings


def parse_java_runtime_error(stderr: str) -> dict | None:
    """Parse Java JVM runtime exception and stack trace.

    Example stderr:
    Exception in thread "main" java.lang.ArithmeticException: / by zero
            at Main.main(Main.java:6)
    """
    if not stderr:
        return None

    # Match: Exception in thread "..." <ExceptionType>: <Message>
    exc_header_pattern = re.compile(
        r'Exception in thread "[^"]*"\s+([\w\.$]+)(?::\s*(.*))?',
        re.MULTILINE,
    )
    header_match = exc_header_pattern.search(stderr)

    if not header_match:
        # Fallback for unwrapped exceptions
        fallback_pattern = re.compile(
            r'([\w\.]+(?:Exception|Error))(?::\s*(.*))?',
            re.MULTILINE,
        )
        header_match = fallback_pattern.search(stderr)

    if not header_match:
        return None

    full_type = header_match.group(1).strip()
    short_type = full_type.split(".")[-1]
    message = (header_match.group(2) or "").strip()

    # Find the line number from the first stack frame matching (Source.java:<line>)
    stack_line_pattern = re.compile(
        r'at\s+[\w\.$]+\([^:]+\.java:(\d+)\)',
        re.MULTILINE,
    )
    stack_match = stack_line_pattern.search(stderr)
    line_num = int(stack_match.group(1)) if stack_match else None

    return {
        "type": short_type,
        "message": message,
        "line": line_num,
        "raw_exception": full_type,
    }
