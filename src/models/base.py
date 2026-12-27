"""Abstract contract for provider-independent LLM backends."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ProviderHealth:
    provider: str
    available: bool
    model: str | None = None
    reason: str = ""
    capabilities: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ModelResponse:
    provider: str
    model: str
    text: str
    data: dict[str, Any] | None = None
    used_fallback: bool = False
    context_truncated: bool = False
    error: str | None = None


class ModelProvider(ABC):
    """Unified interface for local, cloud, and rule-based model providers."""

    name: str = "base"

    @abstractmethod
    def health(self) -> ProviderHealth:
        """Report honest live availability without throwing."""

    @abstractmethod
    def complete(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        model: str | None = None,
    ) -> ModelResponse:
        """Generate a text response."""

    @abstractmethod
    def complete_json(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        schema: dict[str, Any] | None = None,
        model: str | None = None,
    ) -> ModelResponse:
        """Generate a structured JSON response."""
