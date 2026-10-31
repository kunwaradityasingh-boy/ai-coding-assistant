import re
from src.fixer.fix_result import FixResult
from src.fixer.fixer import Fixer
from src.schemas.evidence import CodeEvidence


class JavaFixer(Fixer):
    """Targeted beginner fixer for Java ArithmeticException (division by zero)."""

    def fix(
        self,
        code: str,
        evidence: CodeEvidence,
    ) -> FixResult:
        runtime_error = evidence.runtime_error
        lines = code.splitlines()

        error_line = None
        if runtime_error and runtime_error.get("type") == "ArithmeticException":
            error_line = runtime_error.get("line")
        elif not runtime_error or runtime_error.get("type") == "SandboxUnavailable":
            # Check static / pattern for division by zero in Java
            # Look for variable initialized to 0: e.g. int b = 0; or b = 0;
            zero_vars = set(
                re.findall(
                    r'(?:int|long|short|byte)?\s*([A-Za-z0-9_]+)\s*=\s*0\s*;',
                    code,
                )
            )
            for idx, line in enumerate(lines):
                if "/" in line:
                    match = re.search(r'/\s*([A-Za-z0-9_]+)', line)
                    if match and (
                        match.group(1).strip() in zero_vars
                        or match.group(1).strip() == "0"
                    ):
                        error_line = idx + 1
                        break

        if error_line is None or error_line < 1 or error_line > len(lines):
            return FixResult(
                success=False,
                fixed_code=None,
                explanation="No automatic local fix is available.",
                changes=[],
            )

        target_line = lines[error_line - 1]

        # Check if the target line contains division operator '/'
        if "/" not in target_line:
            return FixResult(
                success=False,
                fixed_code=None,
                explanation="Could not identify division operator on reported line.",
                changes=[],
            )

        # Detect divisor expression: e.g. x / y or 10 / (a + b)
        match = re.search(r'/\s*([A-Za-z0-9_]+)', target_line)
        if not match:
            return FixResult(
                success=False,
                fixed_code=None,
                explanation="Could not parse divisor variable for safety guard.",
                changes=[],
            )

        divisor = match.group(1).strip()
        indent = target_line[:len(target_line) - len(target_line.lstrip())]
        inner_indent = indent + "    "

        # Build defensive if guard
        guard_block = [
            f"{indent}if ({divisor} != 0) {{",
            f"{inner_indent}{target_line.strip()}",
            f"{indent}}} else {{",
            f'{inner_indent}System.out.println("Cannot divide by zero.");',
            f"{indent}}}",
        ]

        new_lines = lines[:error_line - 1] + guard_block + lines[error_line:]
        fixed_code = "\n".join(new_lines) + ("\n" if code.endswith("\n") else "")

        return FixResult(
            success=True,
            fixed_code=fixed_code,
            explanation=f"Added a defensive check (if ({divisor} != 0)) before division.",
            changes=[
                f"Line {error_line}: Wrapped division statement in guard check for {divisor} != 0."
            ],
        )
