"""Free-first, local-first model router with context budgeting, retries, and circuit breaker."""
from __future__ import annotations

import logging
import os
import time
from dataclasses import replace
from typing import Any

from src.models.base import ModelProvider, ModelResponse, ProviderHealth
from src.models.gemini_provider import GeminiProvider
from src.models.ollama_provider import OllamaProvider
from src.models.rules_provider import RulesProvider
from src.security.redaction import redact_secrets

logger = logging.getLogger(__name__)

DEFAULT_MAX_PROMPT_CHARS = 12_000
DEFAULT_CIRCUIT_THRESHOLD = 3
DEFAULT_CIRCUIT_COOLDOWN_SECONDS = 30.0


def apply_context_budget(
    prompt: str,
    max_chars: int = DEFAULT_MAX_PROMPT_CHARS,
) -> tuple[str, bool]:
    if len(prompt) <= max_chars:
        return prompt, False
    return prompt[:max_chars] + "\n... [context truncated to budget]", True


class _CircuitBreaker:
    """Lightweight per-provider circuit breaker."""

    def __init__(
        self,
        threshold: int = DEFAULT_CIRCUIT_THRESHOLD,
        cooldown_seconds: float = DEFAULT_CIRCUIT_COOLDOWN_SECONDS,
    ):
        self.threshold = max(1, threshold)
        self.cooldown_seconds = max(0.0, cooldown_seconds)
        self._failures: dict[str, int] = {}
        self._opened_at: dict[str, float] = {}

    def is_open(self, provider: str) -> bool:
        opened = self._opened_at.get(provider)
        if opened is None:
            return False
        if (time.monotonic() - opened) >= self.cooldown_seconds:
            # Half-open: allow next attempt
            self._opened_at.pop(provider, None)
            self._failures[provider] = 0
            return False
        return True

    def record_success(self, provider: str) -> None:
        self._failures[provider] = 0
        self._opened_at.pop(provider, None)

    def record_failure(self, provider: str) -> None:
        count = self._failures.get(provider, 0) + 1
        self._failures[provider] = count
        if count >= self.threshold:
            self._opened_at[provider] = time.monotonic()

    def state(self, provider: str) -> str:
        return "open" if self.is_open(provider) else "closed"


class ModelRouter:
    """Routes requests across Ollama (local), Gemini (cloud), and Rules (fallback)."""

    def __init__(
        self,
        *,
        ollama: ModelProvider | None = None,
        gemini: ModelProvider | None = None,
        rules: ModelProvider | None = None,
        max_prompt_chars: int = DEFAULT_MAX_PROMPT_CHARS,
        max_retries: int = 0,
        circuit_threshold: int = DEFAULT_CIRCUIT_THRESHOLD,
        circuit_cooldown_seconds: float = DEFAULT_CIRCUIT_COOLDOWN_SECONDS,
    ):
        self.ollama = ollama or OllamaProvider()
        self.gemini = gemini or GeminiProvider()
        self.rules = rules or RulesProvider()
        self.max_prompt_chars = max_prompt_chars
        self.max_retries = max(0, int(max_retries))
        self.breaker = _CircuitBreaker(
            threshold=circuit_threshold,
            cooldown_seconds=circuit_cooldown_seconds,
        )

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
                "circuit_state": self.breaker.state(s.provider),
            }
            for s in statuses
        ]

    def _ordered_providers(self, mode: str) -> list[ModelProvider]:
        m = (mode or "auto").lower()
        if m in ("offline", "local"):
            # Never silently fall back to cloud Gemini in offline/local mode.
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
            if self.breaker.is_open(cand.name) and cand.name != "rules":
                logger.info("Skipping provider '%s' because circuit breaker is open.", cand.name)
                continue

            for attempt in range(self.max_retries + 1):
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
                    self.breaker.record_success(cand.name)
                    return replace(
                        res,
                        used_fallback=(idx > 0),
                        context_truncated=truncated,
                    )
                except Exception as err:
                    last_err = err
                    if cand.name != "rules":
                        self.breaker.record_failure(cand.name)
                    logger.info(
                        "Provider '%s' attempt %d failed: %s",
                        cand.name,
                        attempt + 1,
                        redact_secrets(str(err)),
                    )

        detail = redact_secrets(str(last_err)) if last_err else "all providers unavailable or circuit open"
        raise RuntimeError(f"No model provider succeeded: {detail}")
