"""AI provider abstraction.

Every AI call in the application goes through AIService (app/services/ai/service.py),
which resolves the active provider server-side. Frontend components never talk to
providers and never see credentials.
"""
from __future__ import annotations

import abc
from dataclasses import dataclass, field
from typing import Any

from ...core.errors import AppError


@dataclass
class ProviderConfig:
    id: str
    name: str
    base_url: str
    api_key: str | None = None          # plaintext only in memory, never logged/returned
    model: str | None = None
    embedding_model: str | None = None
    organization_id: str | None = None
    custom_headers: dict[str, str] = field(default_factory=dict)
    purpose: str = "both"               # chat | embeddings | both
    timeout_seconds: float = 45.0
    max_retries: int = 2
    requests_per_minute: int = 60


@dataclass
class ChatResult:
    content: str
    model: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: int = 0
    raw: dict[str, Any] | None = None


@dataclass
class EmbeddingResult:
    embeddings: list[list[float]]
    model: str | None = None
    total_tokens: int | None = None
    latency_ms: int = 0


class ProviderError(AppError):
    """Provider call failed. Carries an actionable, user-safe message and is
    returned to the client as 502 (never a generic 500, never silently
    swallowed)."""

    def __init__(self, message: str, *, status_code: int | None = None, details: Any = None):
        super().__init__(message, status_code=502, code="provider_error", details=details)
        self.provider_status = status_code


class AIProvider(abc.ABC):
    """Consistent interface implemented by every adapter."""

    def __init__(self, config: ProviderConfig):
        self.config = config

    @abc.abstractmethod
    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ChatResult: ...

    @abc.abstractmethod
    def embeddings(self, texts: list[str]) -> EmbeddingResult: ...

    @abc.abstractmethod
    def test_connection(self) -> dict[str, Any]: ...

    @abc.abstractmethod
    def list_models(self) -> list[str]: ...
