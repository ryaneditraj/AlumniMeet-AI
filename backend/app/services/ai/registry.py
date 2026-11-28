"""ProviderRegistry + ProviderResolver.

Loads AI provider configuration from the database (decrypting keys in memory
only), resolves which provider serves chat vs. embeddings, and enforces the
admin's explicit fallback policy. Never returns keys to callers.
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from ...core.security import decrypt_secret
from .base import AIProvider, ProviderConfig, ProviderError
from .openai_compat import OpenAICompatibleAdapter

# Short-lived cache so per-request resolution doesn't hammer the DB, while
# admin changes still take effect quickly (invalidated on write).
_CACHE_TTL_SECONDS = 15.0


@dataclass
class _CachedProviders:
    loaded_at: float
    chat: tuple[ProviderConfig, str] | None        # (config, mode)
    embeddings: tuple[ProviderConfig, str] | None  # (config, mode)
    fallback_enabled: bool


class ProviderRegistry:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cache: _CachedProviders | None = None

    def invalidate(self) -> None:
        with self._lock:
            self._cache = None

    # ------------------------------------------------------------------ #
    def _load(self, db: Session) -> _CachedProviders:
        rows = db.execute(
            text(
                """
                SELECT id, name, base_url, api_key_encrypted, model_name,
                       embedding_model_name, organization_id, custom_headers,
                       purpose, is_chat_default, is_embeddings_default,
                       timeout_seconds, max_retries, requests_per_minute,
                       fallback_enabled, status, is_archived
                FROM ai_providers
                WHERE is_archived = false
                ORDER BY created_at
                """
            )
        ).mappings().all()

        configs: list[tuple[ProviderConfig, dict]] = []
        for r in rows:
            key = None
            if r["api_key_encrypted"]:
                try:
                    key = decrypt_secret(r["api_key_encrypted"])
                except ValueError:
                    # Rotated/misconfigured key — surface rather than crash the app
                    key = None
            cfg = ProviderConfig(
                id=str(r["id"]),
                name=r["name"],
                base_url=r["base_url"],
                api_key=key,
                model=r["model_name"],
                embedding_model=r["embedding_model_name"],
                organization_id=r["organization_id"],
                custom_headers=r["custom_headers"] or {},
                purpose=r["purpose"],
                timeout_seconds=float(r["timeout_seconds"]),
                max_retries=int(r["max_retries"]),
                requests_per_minute=int(r["requests_per_minute"]),
            )
            configs.append((cfg, dict(r)))

        def pick(purpose: str) -> tuple[ProviderConfig, str] | None:
            # Only explicitly ACTIVATED providers resolve (admin clicks
            # "Activate"). A provider that later fails surfaces its errors to
            # callers — never a silent switch to local mode or another model.
            eligible = [(c, r) for c, r in configs if c.purpose in (purpose, "both")]
            if purpose == "chat":
                eligible = [(c, r) for c, r in eligible if r["is_chat_default"]]
            else:
                eligible = [(c, r) for c, r in eligible if r["is_embeddings_default"]]
            if not eligible:
                return None
            cfg, _ = eligible[0]
            if purpose == "chat" and not cfg.model:
                return None
            if purpose == "embeddings" and not cfg.embedding_model:
                return None
            return cfg, "llm"

        chat = pick("chat")
        embeddings = pick("embeddings")
        fallback_enabled = any(bool(r["fallback_enabled"]) for _, r in configs)
        return _CachedProviders(
            loaded_at=time.monotonic(),
            chat=chat,
            embeddings=embeddings,
            fallback_enabled=fallback_enabled,
        )

    def snapshot(self, db: Session) -> _CachedProviders:
        with self._lock:
            if self._cache and (time.monotonic() - self._cache.loaded_at) < _CACHE_TTL_SECONDS:
                return self._cache
            snap = self._load(db)
            self._cache = snap
            return snap

    # ------------------------------------------------------------------ #
    def resolve_chat(self, db: Session) -> tuple[ProviderConfig, str]:
        """Returns (config, mode). mode='local' means no provider configured."""
        snap = self.snapshot(db)
        if snap.chat and snap.chat[0].model:
            return snap.chat[0], "llm"
        return _LOCAL_SENTINEL, "local"

    def resolve_embeddings(self, db: Session) -> tuple[ProviderConfig, str]:
        snap = self.snapshot(db)
        if snap.embeddings and snap.embeddings[0].embedding_model:
            return snap.embeddings[0], "llm"
        return _LOCAL_SENTINEL, "local"

    def fallback_enabled(self, db: Session) -> bool:
        return self.snapshot(db).fallback_enabled

    @staticmethod
    def adapter_for(config: ProviderConfig) -> AIProvider:
        return OpenAICompatibleAdapter(config)


_LOCAL_SENTINEL = ProviderConfig(
    id="local",
    name="Local heuristics",
    base_url="",
    model=None,
    embedding_model="local-hashing-256",
    purpose="both",
)


registry = ProviderRegistry()
