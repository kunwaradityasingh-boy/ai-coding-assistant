"""Local Ollama provider wrapping the existing zero-dependency OllamaClient."""
from __future__ import annotations

import json
import urllib.request
from typing import Any

from src.models.base import ModelProvider, ModelResponse, ProviderHealth
from src.review.ollama_client import OllamaClient


class OllamaProvider(ModelProvider):
    name = "ollama"

    def __init__(self, client: OllamaClient | None = None):
        self.client = client or OllamaClient()

    def health(self) -> ProviderHealth:
        try:
            available = self.client.is_available(timeout=1.0)
            if not available:
                return ProviderHealth(
                    provider=self.name,
                    available=False,
                    model=self.client.model,
                    reason="Ollama daemon is not running locally.",
                    capabilities={"local": True, "offline": True, "json": True},
                )
            models = self.client.list_models(timeout=2.0)
            has_model = self.client.has_model(self.client.model)
            return ProviderHealth(
                provider=self.name,
                available=has_model,
                model=self.client.model,
                reason="" if has_model else f"Configured model '{self.client.model}' is not pulled locally.",
                capabilities={
                    "local": True,
                    "offline": True,
                    "json": True,
                    "installed_models": models,
                },
            )
        except Exception:
            return ProviderHealth(
                provider=self.name,
                available=False,
                model=self.client.model,
                reason="Unable to reach local Ollama daemon.",
                capabilities={"local": True, "offline": True, "json": True},
            )

    def complete(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        model: str | None = None,
    ) -> ModelResponse:
        target_model = model or self.client.model
        endpoint = f"{self.client.base_url}/api/chat"
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": target_model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": 0.1},
        }
        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.client.timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = body.get("message", {}).get("content", "")
        if not text:
            raise ValueError("Ollama returned an empty response.")
        return ModelResponse(provider=self.name, model=target_model, text=text)

    def complete_json(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        schema: dict[str, Any] | None = None,
        model: str | None = None,
    ) -> ModelResponse:
        target_model = model or self.client.model
        client = (
            OllamaClient(
                base_url=self.client.base_url,
                model=target_model,
                timeout=self.client.timeout,
            )
            if model
            else self.client
        )
        raw = client.generate_structured(prompt, system_prompt=system_prompt)
        parsed = json.loads(raw)
        return ModelResponse(provider=self.name, model=target_model, text=raw, data=parsed)
