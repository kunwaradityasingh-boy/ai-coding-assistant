from src.runtime.java_error_parser import (
    parse_java_compilation_error,
    parse_java_compiler_warnings,
)
from src.runtime.java_runner import run_java_code


def parse_java_code(code: str, compiler_runner=None):
    """Verify Java code syntax using compiler verification.

    Returns:
    {
        "success": bool,
        "error": dict | None,
        "warnings": list[dict],
        "infrastructure_error": bool,
    }
    """
    if not code or not code.strip():
        return {
            "success": False,
            "error": {
                "type": "CompilationError",
                "message": "Code is empty.",
                "line": None,
                "column": None,
            },
            "warnings": [],
            "infrastructure_error": False,
        }

    runner = compiler_runner if compiler_runner is not None else (
        lambda c: run_java_code(c, compile_only=True)
    )
    result = runner(code)

    if result.get("infrastructure_error", False):
        return {
            "success": False,
            "error": {
                "type": "SandboxUnavailable",
                "message": result["stderr"],
                "line": None,
                "column": None,
            },
            "warnings": [],
            "infrastructure_error": True,
        }

    if not result["success"]:
        error = parse_java_compilation_error(result["stderr"])
        if not error:
            error = {
                "type": "CompilationError",
                "message": result["stderr"].strip() or "Compilation failed.",
                "line": None,
                "column": None,
            }
        warnings = parse_java_compiler_warnings(result.get("stderr", ""))
        return {
            "success": False,
            "error": error,
            "warnings": warnings,
            "infrastructure_error": False,
        }

    warnings = parse_java_compiler_warnings(result.get("stderr", ""))
    return {
        "success": True,
        "error": None,
        "warnings": warnings,
        "infrastructure_error": False,
    }
