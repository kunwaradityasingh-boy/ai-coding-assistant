import ast

from src.fixer.fixer import Fixer
from src.fixer.fix_result import FixResult
from src.schemas.evidence import CodeEvidence


class LocalFixer(Fixer):

    def fix(
        self,
        code: str,
        evidence: CodeEvidence,
    ) -> FixResult:

        runtime_error = evidence.runtime_error

        try:
            tree = ast.parse(code)
        except SyntaxError:
            return FixResult(
                success=False,
                fixed_code=None,
                explanation=(
                    "The original code could not be parsed safely."
                ),
                changes=[],
            )

        division_node = None
        for node in ast.walk(tree):
            if isinstance(node, ast.BinOp) and isinstance(
                node.op,
                ast.Div,
            ):
                division_node = node
                break

        if division_node is None:
            return FixResult(
                success=False,
                fixed_code=None,
                explanation=(
                    "No automatic local fix is available."
                ),
                changes=[],
            )

        # Check whether zero division is indicated by runtime error OR static AST assignment/call
        is_zero_division = False
        if runtime_error and runtime_error.get("type") == "ZeroDivisionError":
            is_zero_division = True
        elif not runtime_error or runtime_error.get("type") == "SandboxUnavailable":
            zero_vars = set()
            for node in ast.walk(tree):
                if isinstance(node, ast.Assign):
                    if isinstance(node.value, ast.Constant) and node.value.value == 0:
                        for target in node.targets:
                            if isinstance(target, ast.Name):
                                zero_vars.add(target.id)
                elif isinstance(node, ast.FunctionDef):
                    params = [arg.arg for arg in node.args.args]
                    for sub in ast.walk(tree):
                        if (
                            isinstance(sub, ast.Call)
                            and isinstance(sub.func, ast.Name)
                            and sub.func.id == node.name
                        ):
                            for idx, arg in enumerate(sub.args):
                                if (
                                    idx < len(params)
                                    and isinstance(arg, ast.Constant)
                                    and arg.value == 0
                                ):
                                    zero_vars.add(params[idx])

            if isinstance(division_node.right, ast.Name) and division_node.right.id in zero_vars:
                is_zero_division = True
            elif isinstance(division_node.right, ast.Constant) and division_node.right.value == 0:
                is_zero_division = True

        if not is_zero_division:
            return FixResult(
                success=False,
                fixed_code=None,
                explanation="No automatic local fix is available.",
                changes=[],
            )

        if not isinstance(
            division_node.right,
            ast.Name,
        ):
            return FixResult(
                success=False,
                fixed_code=None,
                explanation=(
                    "The divisor is not a simple variable, "
                    "so an automatic fix is not applied."
                ),
                changes=[],
            )

        divisor_name = division_node.right.id

        source_lines = code.splitlines()
        division_line = division_node.lineno - 1

        if division_line < 0 or division_line >= len(source_lines):
            return FixResult(
                success=False,
                fixed_code=None,
                explanation=(
                    "The division line could not be located safely."
                ),
                changes=[],
            )

        original_line = source_lines[division_line]

        indentation = original_line[
            :len(original_line) - len(original_line.lstrip())
        ]

        fixed_lines = list(source_lines)

        fixed_lines[division_line] = (
            f"{indentation}if {divisor_name} != 0:"
        )

        fixed_lines.insert(
            division_line + 1,
            f"{indentation}    {original_line.lstrip()}",
        )

        fixed_lines.insert(
            division_line + 2,
            f"{indentation}else:",
        )

        fixed_lines.insert(
            division_line + 3,
            (
                f'{indentation}    '
                f'print("Cannot divide by zero.")'
            ),
        )

        fixed_code = "\n".join(fixed_lines) + "\n"

        return FixResult(
            success=True,
            fixed_code=fixed_code,
            explanation=(
                "The divisor is checked before division while "
                "preserving the original code and variable names."
            ),
            changes=[
                f"Added a zero check for '{divisor_name}'.",
                "Preserved the original division statement.",
            ],
        )
