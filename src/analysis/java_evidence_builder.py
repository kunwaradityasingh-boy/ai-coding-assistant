from src.runtime.java_error_parser import (
    parse_java_compilation_error,
    parse_java_compiler_warnings,
    parse_java_runtime_error,
)
from src.runtime.java_runner import run_java_code
from src.schemas.evidence import CodeEvidence


def build_java_evidence(
    code: str,
    runner=None,
) -> CodeEvidence:
    """Build unified CodeEvidence for Java source code.

    Executes compile-and-run pipeline via runner, extracting:
    - Compilation errors (syntax_valid = False)
    - Compiler warnings (-Xlint)
    - Runtime execution results (stdout, stderr, exit code)
    - Runtime exceptions (ArithmeticException, NullPointerException, etc.)
    """
    execution_runner = runner or run_java_code
    result = execution_runner(code)

    # 1. Check for infrastructure failures (Docker unavailable)
    if result.get("infrastructure_error", False):
        return CodeEvidence(
            syntax_valid=False,
            ast_tree=None,
            syntax_error={
                "type": "SandboxUnavailable",
                "message": result.get("stderr", "Execution sandbox unavailable."),
                "line": None,
                "column": None,
            },
            static_issues=[],
            runtime_result=result,
            runtime_error={
                "type": "SandboxUnavailable",
                "message": result.get("stderr", "Execution sandbox unavailable."),
                "line": None,
            },
            language="java",
        )

    # 2. Check for timeout
    if result.get("timed_out", False):
        return CodeEvidence(
            syntax_valid=True,
            ast_tree=None,
            syntax_error=None,
            static_issues=[],
            runtime_result=result,
            runtime_error={
                "type": "ExecutionTimeout",
                "message": "Execution timed out.",
                "line": None,
            },
            language="java",
        )

    # 3. Check for compilation failure
    if result.get("is_compilation_error", False) or (
        not result["success"]
        and "error:" in result.get("stderr", "").lower()
        and "exception in thread" not in result.get("stderr", "").lower()
    ):
        comp_error = parse_java_compilation_error(result["stderr"])
        if not comp_error:
            comp_error = {
                "type": "CompilationError",
                "message": result["stderr"].strip() or "Compilation failed.",
                "line": None,
                "column": None,
            }
        warnings = parse_java_compiler_warnings(result.get("stderr", ""))
        return CodeEvidence(
            syntax_valid=False,
            ast_tree=None,
            syntax_error=comp_error,
            static_issues=warnings,
            runtime_result=None,
            runtime_error=None,
            language="java",
        )

    # 4. Compilation succeeded -> Extract static warnings and runtime exceptions
    warnings = parse_java_compiler_warnings(result.get("stderr", ""))
    runtime_error = None

    if not result["success"]:
        runtime_error = parse_java_runtime_error(result.get("stderr", ""))
        if not runtime_error:
            runtime_error = {
                "type": "RuntimeError",
                "message": result.get("stderr", "").strip(),
                "line": None,
            }

    return CodeEvidence(
        syntax_valid=True,
        ast_tree=None,
        syntax_error=None,
        static_issues=warnings,
        runtime_result=result,
        runtime_error=runtime_error,
        language="java",
    )
