from dataclasses import dataclass, field


@dataclass
class VerificationResult:
    success: bool
    syntax_valid: bool
    runtime_success: bool | None = None
    errors: list[str] = field(default_factory=list)
    details: list[str] = field(default_factory=list)
    status: str = ""

    def __post_init__(self):
        if not self.status:
            if any(
                "sandbox unavailable" in str(e).lower()
                or "infrastructure" in str(e).lower()
                for e in self.errors
            ):
                self.status = "INCONCLUSIVE"
            elif self.success:
                self.status = "VERIFIED"
            else:
                self.status = "FAILED"
