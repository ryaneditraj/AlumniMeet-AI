"""Register OpenAI-compatible platforms from environment variables.

Nothing here is activated. A key that authenticates but cannot chat (for
example an empty credit balance) must not replace the local heuristic the
demo runs on. A super admin tests a provider, then activates it.

Supported variables (any subset):

  OPENAI_API_KEY          https://api.openai.com/v1
  GROQ_API_KEY            https://api.groq.com/openai/v1
  GEMINI_API_KEY          Google’s OpenAI-compatible endpoint
  GOOGLE_API_KEY          same as GEMINI_API_KEY when GEMINI_API_KEY is unset
  OPENROUTER_API_KEY      https://openrouter.ai/api/v1
  MISTRAL_API_KEY         https://api.mistral.ai/v1
  TOGETHER_API_KEY        https://api.together.xyz/v1
  HACKCLUB_API_KEY        https://ai.hackclub.com/proxy/v1
"""
from __future__ import annotations

import os

from sqlalchemy import text

from ...core.database import session_scope
from ...core.security import encrypt_secret, mask_secret
from .registry import registry

# name, env var, base url, chat model, embedding model or None, purpose
PLATFORMS: tuple[tuple[str, str, str, str, str | None, str], ...] = (
    (
        "OpenAI",
        "OPENAI_API_KEY",
        "https://api.openai.com/v1",
        "gpt-4o-mini",
        "text-embedding-3-small",
        "both",
    ),
    (
        "Groq",
        "GROQ_API_KEY",
        "https://api.groq.com/openai/v1",
        "llama-3.3-70b-versatile",
        None,
        "chat",
    ),
    (
        "Google Gemini",
        "GEMINI_API_KEY",
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-2.0-flash",
        None,
        "chat",
    ),
    (
        "OpenRouter",
        "OPENROUTER_API_KEY",
        "https://openrouter.ai/api/v1",
        "openrouter/free",
        None,
        "chat",
    ),
    (
        "Mistral",
        "MISTRAL_API_KEY",
        "https://api.mistral.ai/v1",
        "mistral-small-latest",
        "mistral-embed",
        "both",
    ),
    (
        "Together",
        "TOGETHER_API_KEY",
        "https://api.together.xyz/v1",
        "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo",
        None,
        "chat",
    ),
    (
        "Hack Club",
        "HACKCLUB_API_KEY",
        os.environ.get("HACKCLUB_BASE_URL", "https://ai.hackclub.com/proxy/v1").rstrip("/"),
        os.environ.get("HACKCLUB_MODEL", "openai/gpt-4o-mini"),
        os.environ.get("HACKCLUB_EMBEDDING_MODEL") or None,
        "both" if os.environ.get("HACKCLUB_EMBEDDING_MODEL") else "chat",
    ),
)


def _key_for(env_name: str) -> str:
    if env_name == "GEMINI_API_KEY":
        return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    return os.environ.get(env_name, "")


def bootstrap_providers_from_env() -> list[str]:
    """Upsert providers for every platform whose key is present. Never activates."""
    created: list[str] = []
    with session_scope() as db:
        for name, env_name, base_url, model, embed, purpose in PLATFORMS:
            secret = _key_for(env_name).strip()
            if not secret:
                continue
            base_url = base_url.rstrip("/")
            existing = db.execute(
                text(
                    """
                    SELECT id FROM ai_providers
                    WHERE name = :n AND is_archived = false
                    """
                ),
                {"n": name},
            ).first()
            encrypted = encrypt_secret(secret)
            hint = mask_secret(secret)
            if existing:
                db.execute(
                    text(
                        """
                        UPDATE ai_providers
                        SET base_url = :u,
                            api_key_encrypted = :k,
                            api_key_hint = :h,
                            model_name = :m,
                            embedding_model_name = :e,
                            purpose = :p,
                            updated_at = now()
                        WHERE id = :id
                        """
                    ),
                    {
                        "u": base_url,
                        "k": encrypted,
                        "h": hint,
                        "m": model,
                        "e": embed,
                        "p": purpose,
                        "id": existing.id,
                    },
                )
            else:
                db.execute(
                    text(
                        """
                        INSERT INTO ai_providers
                          (name, base_url, api_key_encrypted, api_key_hint,
                           model_name, embedding_model_name, purpose, status)
                        VALUES (:n, :u, :k, :h, :m, :e, :p, 'untested')
                        """
                    ),
                    {
                        "n": name,
                        "u": base_url,
                        "k": encrypted,
                        "h": hint,
                        "m": model,
                        "e": embed,
                        "p": purpose,
                    },
                )
            created.append(name)
    if created:
        registry.invalidate()
        print(f"[ai] registered inactive providers from env: {', '.join(created)}")
    return created
