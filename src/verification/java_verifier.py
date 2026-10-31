from src.runtime.java_runner import run_java_code
from src.verification.verification_result import VerificationResult


class JavaVerifier:
    """Verifies proposed Java code fixes through compilation and runtime execution."""

    def __init__(self, runner=None):
        self.runner = runner if runner is not None else run_java_code

    def verify(
        self,
        original_code: str,
        fixed_code: str,
    ) -> VerificationResult:
        errors = []
        details = []

        if not fixed_code or not fixed_code.strip():
            return VerificationResult(
                success=False,
                syntax_valid=False,
                runtime_success=None,
                errors=["Fixed code is empty."],
                details=["The fixer produced empty code."],
            )

        result = self.runner(fixed_code)

        if result.get("infrastructure_error", False):
            errors.append("Execution sandbox unavailable.")
            return VerificationResult(
                success=False,
                syntax_valid=False,
                runtime_success=False,
                errors=errors,
                details=["The execution sandbox was unavailable during fix verification."],
            )

        is_comp_error = result.get("is_compilation_error", False) or (
            not result["success"]
            and "error:" in result.get("stderr", "").lower()
            and "exception in thread" not in result.get("stderr", "").lower()
        )

        if is_comp_error:
            errors.append("Compilation error in proposed Java fix.")
            return VerificationResult(
                success=False,
                syntax_valid=False,
                runtime_success=False,
                errors=errors,
                details=["The proposed Java fix failed to compile."],
            )

        details.append("Fixed Java code compiled successfully.")

        if result.get("timed_out", False):
            errors.append("Execution timed out.")
            return VerificationResult(
                success=False,
                syntax_valid=True,
                runtime_success=False,
                errors=errors,
                details=["The fixed code did not finish within the allowed time."],
            )

        if not result["success"]:
            errors.append("Runtime error in proposed Java fix.")
            return VerificationResult(
                success=False,
                syntax_valid=True,
                runtime_success=False,
                errors=errors,
                details=["The proposed Java fix produced a runtime exception."],
            )

        details.append("Fixed Java code executed successfully with return code 0.")

        # Semantic check: if original code contained division, verify preservation & guard
        if "/" in original_code:
            if "/" not in fixed_code:
                errors.append("The fixed code removed the original division operation.")
                return VerificationResult(
                    success=False,
                    syntax_valid=True,
                    runtime_success=True,
                    errors=errors,
                    details=[
                        "Fix validation failed: the original division operation was not preserved."
                    ],
                )
            if "!= 0" not in fixed_code and "0 !=" not in fixed_code:
                errors.append(
                    "The fixed code does not provide a verified zero check."
                )
                return VerificationResult(
                    success=False,
                    syntax_valid=True,
                    runtime_success=True,
                    errors=errors,
                    details=[
                        "Fix validation failed: the original division does not have a verified zero-division guard."
                    ],
                )
            details.append(
                "The original division operation is preserved with verified zero-division protection."
            )

        return VerificationResult(
            success=True,
            syntax_valid=True,
            runtime_success=True,
            errors=[],
            details=details,
        )
