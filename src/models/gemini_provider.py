"""Cloud Gemini provider wrapping the existing GeminiClient."""
from __future__ import annotations

import json
from typing import Any

from src.models.base import ModelProvider, ModelResponse, ProviderHealth
from src.review.ai_config import GEMINI_API_KEY
from src.review.gemini_client import GEMINI_MODEL, GeminiClient


class GeminiProvider(ModelProvider):
    name = "gemini"

    def __init__(self, client: GeminiClient | None = None):
        self._client = client

    def _get_client(self, model: str | None = None) -> GeminiClient:
        if self._client is not None:
            return self._client
        return GeminiClient(model=model)

    def health(self) -> ProviderHealth:
        configured = bool(GEMINI_API_KEY) or self._client is not None
        return ProviderHealth(
            provider=self.name,
            available=configured,
            model=GEMINI_MODEL,
            reason="" if configured else "GEMINI_API_KEY is not configured.",
            capabilities={"local": False, "offline": False, "json": True},
        )

    def complete(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        model: str | None = None,
    ) -> ModelResponse:
        client = self._get_client(model=model)
        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        text = client.generate(full_prompt)
        return ModelResponse(
            provider=self.name,
            model=getattr(client, "model", GEMINI_MODEL),
            text=text,
        )

    def complete_json(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        schema: dict[str, Any] | None = None,
        model: str | None = None,
    ) -> ModelResponse:
        client = self._get_client(model=model)
        full_prompt = f"{system_prompt}\n\n{prompt}" if system_prompt else prompt
        if schema is not None:
            raw = client.generate_structured(full_prompt, schema)
        else:
            raw = client.generate(full_prompt)
        parsed: dict[str, Any] | None = None
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                parsed = obj
        except Exception:
            parsed = None
        return ModelResponse(
            provider=self.name,
            model=getattr(client, "model", GEMINI_MODEL),
            text=raw,
            data=parsed,
        )
