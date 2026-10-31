import re


def parse_runtime_error(stderr: str):
    if not stderr:
        return {"type": None, "message": None, "line": None}

    line_match = re.search(r'File ".*?", line (\d+)', stderr)
    line = int(line_match.group(1)) if line_match else None

    lines = [ln.strip() for ln in stderr.strip().splitlines() if ln.strip()]
    if lines:
        last_line = lines[-1]
        match = re.match(r"^([a-zA-Z_][a-zA-Z0-9_.]*?)(?::\s*(.*))?$", last_line)
        if match and ("Traceback" not in match.group(1)):
            return {
                "type": match.group(1),
                "message": match.group(2) if match.group(2) is not None else "",
                "line": line,
            }

    error_match = re.search(r"^(\w+Error)(?::\s*(.*))?$", stderr, re.MULTILINE)
    if error_match:
        error_type = error_match.group(1)
        message = error_match.group(2) if error_match.group(2) is not None else ""
    else:
        error_type = None
        message = None

    return {
        "type": error_type,
        "message": message,
        "line": line,
    }
