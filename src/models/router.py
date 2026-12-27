"""Free-first, local-first model router with context budgeting and fallback."""
from __future__ import annotations

import logging
import os
from dataclasses import replace
from typing import Any

from src.models.base import ModelProvider, ModelResponse, ProviderHealth
from src.models.gemini_provider import GeminiProvider
from src.models.ollama_provider import OllamaProvider
from src.models.rules_provider import RulesProvider

logger = logging.getLogger(__name__)

DEFAULT_MAX_PROMPT_CHARS = 12_000


def apply_context_budget(
    prompt: str,
    max_chars: int = DEFAULT_MAX_PROMPT_CHARS,
) -> tuple[str, bool]:
    if len(prompt) <= max_chars:
        return prompt, False
    return prompt[:max_chars] + "\n... [context truncated to budget]", True


class ModelRouter:
    """Routes requests across Ollama (local), Gemini (cloud), and Rules (fallback)."""

    def __init__(
        self,
        *,
        ollama: ModelProvider | None = None,
        gemini: ModelProvider | None = None,
        rules: ModelProvider | None = None,
        max_prompt_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    ):
        self.ollama = ollama or OllamaProvider()
        self.gemini = gemini or GeminiProvider()
        self.rules = rules or RulesProvider()
        self.max_prompt_chars = max_prompt_chars

    def status(self) -> list[dict[str, Any]]:
        statuses: list[ProviderHealth] = [
            self.ollama.health(),
            self.gemini.health(),
            self.rules.health(),
        ]
        return [
            {
                "provider": s.provider,
                "available": s.available,
                "model": s.model,
                "reason": s.reason,
                "capabilities": s.capabilities,
            }
            for s in statuses
        ]

    def _ordered_providers(self, mode: str) -> list[ModelProvider]:
        m = (mode or "auto").lower()
        if m in ("offline", "local"):
            return [self.ollama, self.rules]
        if m == "online":
            return [self.gemini]
        priority = os.getenv("MODEL_PRIORITY", "local-first").lower()
        if priority == "cloud-first":
            return [self.gemini, self.ollama, self.rules]
        return [self.ollama, self.gemini, self.rules]

    def complete(
        self,
        prompt: str,
        *,
        mode: str = "auto",
        provider: str | None = None,
        model: str | None = None,
        system_prompt: str | None = None,
        expect_json: bool = False,
        schema: dict[str, Any] | None = None,
    ) -> ModelResponse:
        budgeted, truncated = apply_context_budget(prompt, self.max_prompt_chars)

        if provider:
            mapping = {
                "ollama": self.ollama,
                "gemini": self.gemini,
                "rules": self.rules,
            }
            chosen = mapping.get(provider.lower())
            if chosen is None:
                raise ValueError(f"Unsupported provider: {provider}")
            candidates = [chosen]
        else:
            candidates = self._ordered_providers(mode)

        last_err: Exception | None = None
        for idx, cand in enumerate(candidates):
            try:
                if expect_json:
                    res = cand.complete_json(
                        budgeted,
                        system_prompt=system_prompt,
                        schema=schema,
                        model=model,
                    )
                else:
                    res = cand.complete(
                        budgeted,
                        system_prompt=system_prompt,
                        model=model,
                    )
                return replace(
                    res,
                    used_fallback=(idx > 0),
                    context_truncated=truncated,
                )
            except Exception as err:
                last_err = err
                logger.info("Provider '%s' failed: %s", cand.name, err)

        raise RuntimeError(f"No model provider succeeded: {last_err}")
