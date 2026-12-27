"""Deterministic offline fallback provider (zero network, zero RAM overhead)."""
from __future__ import annotations

import json
from typing import Any

from src.models.base import ModelProvider, ModelResponse, ProviderHealth


class RulesProvider(ModelProvider):
    name = "rules"

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            provider=self.name,
            available=True,
            model="deterministic-rules-v1",
            reason="",
            capabilities={"local": True, "offline": True, "json": True},
        )

    def complete(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        model: str | None = None,
    ) -> ModelResponse:
        summary = (
            "Offline deterministic mode is active (no local Ollama or cloud Gemini "
            "model was available). Your prompt was received safely without external "
            "transmission."
        )
        return ModelResponse(
            provider=self.name,
            model="deterministic-rules-v1",
            text=summary,
        )

    def complete_json(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        schema: dict[str, Any] | None = None,
        model: str | None = None,
    ) -> ModelResponse:
        data = {
            "summary": "Offline deterministic fallback response.",
            "provider": self.name,
            "note": "Start Ollama locally or configure GEMINI_API_KEY for LLM output.",
        }
        return ModelResponse(
            provider=self.name,
            model="deterministic-rules-v1",
            text=json.dumps(data),
            data=data,
        )
