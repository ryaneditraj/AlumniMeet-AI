"""OpenAI-compatible adapter.

Works with any endpoint exposing the OpenAI REST shape:
  POST {base}/chat/completions
  POST {base}/embeddings
  GET  {base}/models

Used for OpenAI, Hack Club AI, and any other OpenAI-compatible provider.
The base URL, key and model are entirely administrator-configured — nothing
about a specific provider is hardcoded here.
"""
from __future__ import annotations

import json
import time
from typing import Any

import httpx

from .base import AIProvider, ChatResult, EmbeddingResult, ProviderConfig, ProviderError

_SAFE_ERROR_CHARS = 280


def _clean_error(text: str) -> str:
    """Keep provider errors actionable but bounded and free of header noise."""
    text = " ".join((text or "").split())
    return text[:_SAFE_ERROR_CHARS]


class OpenAICompatibleAdapter(AIProvider):
    def __init__(self, config: ProviderConfig):
        super().__init__(config)
        self._base = config.base_url.rstrip("/")

    # ------------------------------------------------------------------ #
    # internals
    # ------------------------------------------------------------------ #
    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", **(self.config.custom_headers or {})}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"
        if self.config.organization_id:
            headers["OpenAI-Organization"] = self.config.organization_id
        return headers

    def _post(self, path: str, payload: dict[str, Any]) -> tuple[dict, float]:
        url = f"{self._base}{path}"
        attempts = max(1, self.config.max_retries + 1)
        last_error: Exception | None = None
        started = time.perf_counter()
        for attempt in range(attempts):
            try:
                with httpx.Client(timeout=self.config.timeout_seconds) as client:
                    resp = client.post(url, json=payload, headers=self._headers())
            except httpx.TimeoutException as exc:
                last_error = ProviderError(
                    f"Provider timed out after {self.config.timeout_seconds:.0f}s "
                    f"({self.config.name}). Check the base URL and network, then retry."
                )
            except httpx.HTTPError as exc:
                last_error = ProviderError(
                    f"Could not reach provider '{self.config.name}': {_clean_error(str(exc))}"
                )
            else:
                if resp.status_code == 200:
                    try:
                        return resp.json(), (time.perf_counter() - started) * 1000
                    except json.JSONDecodeError:
                        last_error = ProviderError(
                            f"Provider '{self.config.name}' returned invalid JSON."
                        )
                        break
                body = _clean_error(resp.text)
                if resp.status_code in (401, 403):
                    last_error = ProviderError(
                        f"Authentication failed for '{self.config.name}' (HTTP {resp.status_code}). "
                        f"Update the API key in AI Configuration. {body}",
                        status_code=resp.status_code,
                    )
                    break  # auth errors won't fix themselves on retry
                if resp.status_code == 404:
                    last_error = ProviderError(
                        f"Endpoint or model not found at '{self.config.name}' (HTTP 404). "
                        f"Verify the API base URL and model identifier. {body}",
                        status_code=404,
                    )
                    break
                if resp.status_code == 429:
                    last_error = ProviderError(
                        f"Provider '{self.config.name}' rate limited the request (HTTP 429). "
                        f"Retry shortly or lower the request rate. {body}",
                        status_code=429,
                    )
                elif resp.status_code >= 500:
                    last_error = ProviderError(
                        f"Provider '{self.config.name}' server error (HTTP {resp.status_code}). {body}",
                        status_code=resp.status_code,
                    )
                else:
                    last_error = ProviderError(
                        f"Provider '{self.config.name}' rejected the request "
                        f"(HTTP {resp.status_code}). {body}",
                        status_code=resp.status_code,
                    )
                    break
            if attempt < attempts - 1:
                time.sleep(0.75 * (2**attempt))  # exponential backoff
        raise last_error or ProviderError(f"Provider '{self.config.name}' request failed")

    @staticmethod
    def _usage(data: dict) -> tuple[int | None, int | None, int | None]:
        u = data.get("usage") or {}
        return u.get("prompt_tokens"), u.get("completion_tokens"), u.get("total_tokens")

    # ------------------------------------------------------------------ #
    # interface
    # ------------------------------------------------------------------ #
    def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> ChatResult:
        if not self.config.model:
            raise ProviderError(
                f"Provider '{self.config.name}' has no chat model configured. "
                "Set a model identifier in AI Configuration."
            )
        payload: dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if response_format:
            payload["response_format"] = response_format
        data, latency = self._post("/chat/completions", payload)
        try:
            content = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError):
            raise ProviderError(
                f"Provider '{self.config.name}' returned an unexpected chat completion shape."
            )
        pt, ct, tt = self._usage(data)
        return ChatResult(
            content=content,
            model=data.get("model", self.config.model),
            prompt_tokens=pt,
            completion_tokens=ct,
            total_tokens=tt,
            latency_ms=int(latency),
            raw={"id": data.get("id")},
        )

    def embeddings(self, texts: list[str]) -> EmbeddingResult:
        if not self.config.embedding_model:
            raise ProviderError(
                f"Provider '{self.config.name}' has no embedding model configured. "
                "Set an embedding model in AI Configuration (or configure a separate "
                "embeddings provider)."
            )
        data, latency = self._post(
            "/embeddings", {"model": self.config.embedding_model, "input": texts}
        )
        try:
            rows = sorted(data["data"], key=lambda r: r["index"])
            vectors = [r["embedding"] for r in rows]
        except (KeyError, TypeError):
            raise ProviderError(
                f"Provider '{self.config.name}' returned an unexpected embeddings shape."
            )
        return EmbeddingResult(
            embeddings=vectors,
            model=data.get("model", self.config.embedding_model),
            total_tokens=(data.get("usage") or {}).get("total_tokens"),
            latency_ms=int(latency),
        )

    def test_connection(self) -> dict[str, Any]:
        started = time.perf_counter()
        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                resp = client.get(f"{self._base}/models", headers=self._headers())
            latency = int((time.perf_counter() - started) * 1000)
            if resp.status_code == 200:
                try:
                    ids = [m.get("id") for m in resp.json().get("data", []) if m.get("id")]
                except Exception:
                    ids = []
                return {"ok": True, "latency_ms": latency, "models": ids[:50]}
            # Some compatible endpoints don't implement /models — fall back to a
            # minimal chat call so "Test connection" still verifies credentials.
            if resp.status_code == 404 and self.config.model:
                self.chat([{"role": "user", "content": "ping"}], max_tokens=1)
                return {"ok": True, "latency_ms": latency, "models": [], "note": "verified via chat"}
            body = _clean_error(resp.text)
            return {
                "ok": False,
                "latency_ms": latency,
                "error": f"HTTP {resp.status_code}: {body}",
            }
        except ProviderError as exc:
            return {"ok": False, "error": exc.message}
        except httpx.HTTPError as exc:
            return {
                "ok": False,
                "error": f"Could not reach '{self.config.base_url}': {_clean_error(str(exc))}",
            }

    def list_models(self) -> list[str]:
        try:
            with httpx.Client(timeout=self.config.timeout_seconds) as client:
                resp = client.get(f"{self._base}/models", headers=self._headers())
            if resp.status_code == 200:
                return [m.get("id") for m in resp.json().get("data", []) if m.get("id")]
        except httpx.HTTPError:
            pass
        return []
