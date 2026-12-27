"""Unified toolkit actions (explain, refactor, docs, tests) via ModelRouter."""
from __future__ import annotations

from typing import Any

from src.models.router import ModelRouter

_PROMPTS = {
    "explain": "Explain clearly what this {language} code does, its flow, and key edge cases.",
    "refactor": "Suggest minimal, safe refactoring improvements for this {language} code without changing behavior.",
    "docs": "Generate concise docstrings/documentation for the functions and classes in this {language} code.",
    "tests": "Write concise unit tests covering happy path and edge cases for this {language} code.",
}


def run_toolkit_action(
    action: str,
    code: str,
    *,
    language: str = "python",
    mode: str = "auto",
    router: ModelRouter | None = None,
) -> dict[str, Any]:
    if action not in _PROMPTS:
        raise ValueError(f"Unsupported toolkit action: {action}")
    rt = router or ModelRouter()
    system = _PROMPTS[action].format(language=language)
    prompt = f"Language: {language}\n\n```{language}\n{code}\n```"
    res = rt.complete(prompt, mode=mode, system_prompt=system)
    return {
        "action": action,
        "language": language,
        "provider": res.provider,
        "model": res.model,
        "used_fallback": res.used_fallback,
        "context_truncated": res.context_truncated,
        "output": res.text,
    }
