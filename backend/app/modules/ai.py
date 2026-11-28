"""AI configuration & usage (Admin → AI Configuration).

Providers are OpenAI-compatible endpoints configured entirely by the
administrator (base URL, key, model, embedding model, headers…). Keys are
encrypted at rest, masked in responses, and never returned in full.
"""
from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text

from ..core.audit import audit
from ..core.auth import CurrentUserDep, DbDep, require_super_admin, require_roles
from ..core.errors import NotFoundError, ValidationAppError
from ..core.security import decrypt_secret, encrypt_secret, mask_secret
from ..services.ai.registry import registry
from ..services.ai.service import ai_service
from ..services.ai.usage import usage_rollup

router = APIRouter(prefix="/api/ai", tags=["ai"])


# --------------------------------------------------------------------------- #
# Schemas
# --------------------------------------------------------------------------- #
class ProviderIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    base_url: str = Field(min_length=8, max_length=300)
    api_key: str | None = Field(default=None, max_length=400)
    model_name: str | None = Field(default=None, max_length=120)
    embedding_model_name: str | None = Field(default=None, max_length=120)
    organization_id: str | None = Field(default=None, max_length=120)
    custom_headers: dict[str, str] = Field(default_factory=dict)
    purpose: Literal["chat", "embeddings", "both"] = "both"
    timeout_seconds: float = Field(default=45, ge=5, le=180)
    max_retries: int = Field(default=2, ge=0, le=5)
    requests_per_minute: int = Field(default=60, ge=1, le=10_000)
    fallback_enabled: bool = False

    @field_validator("base_url")
    @classmethod
    def _http(cls, v: str) -> str:
        v = v.strip().rstrip("/")
        if not v.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        return v

    @field_validator("custom_headers")
    @classmethod
    def _headers(cls, v: dict[str, str]) -> dict[str, str]:
        if len(v) > 20:
            raise ValueError("at most 20 custom headers")
        for k, val in v.items():
            if not k or len(k) > 100 or len(str(val)) > 500:
                raise ValueError("invalid header")
            low = k.lower()
            if low in ("authorization", "api-key"):
                raise ValueError(
                    "Put credentials in the API key field — custom headers must not "
                    "carry secrets (they are stored unencrypted)."
                )
        return v


class ProviderPatch(BaseModel):
    name: str | None = None
    base_url: str | None = None
    api_key: str | None = None          # None = unchanged; "" = clear
    clear_api_key: bool = False
    model_name: str | None = None
    embedding_model_name: str | None = None
    organization_id: str | None = None
    custom_headers: dict[str, str] | None = None
    purpose: Literal["chat", "embeddings", "both"] | None = None
    timeout_seconds: float | None = None
    max_retries: int | None = None
    requests_per_minute: int | None = None
    fallback_enabled: bool | None = None


def _public(row) -> dict[str, Any]:
    """Safe representation — NEVER includes api_key_encrypted or plaintext keys."""
    return {
        "id": str(row["id"]),
        "name": row["name"],
        "base_url": row["base_url"],
        "api_key_masked": mask_secret(_peek(row)) if row["api_key_encrypted"] else None,
        "has_api_key": bool(row["api_key_encrypted"]),
        "model_name": row["model_name"],
        "embedding_model_name": row["embedding_model_name"],
        "organization_id": row["organization_id"],
        "custom_headers": row["custom_headers"] or {},
        "purpose": row["purpose"],
        "is_chat_default": row["is_chat_default"],
        "is_embeddings_default": row["is_embeddings_default"],
        "status": row["status"],
        "last_test_at": row["last_test_at"].isoformat() if row["last_test_at"] else None,
        "last_success_at": row["last_success_at"].isoformat() if row["last_success_at"] else None,
        "last_error": row["last_error"],
        "timeout_seconds": row["timeout_seconds"],
        "max_retries": row["max_retries"],
        "requests_per_minute": row["requests_per_minute"],
        "fallback_enabled": row["fallback_enabled"],
        "is_archived": row["is_archived"],
        "created_at": row["created_at"].isoformat() if row["created_at"] else None,
        "updated_at": row["updated_at"].isoformat() if row["updated_at"] else None,
    }


def _peek(row) -> str:
    """Last-4 hint is stored separately; reconstruct display from hint if present."""
    return row["api_key_hint"] or ""


_SELECT = """
    SELECT id, name, base_url, api_key_encrypted, api_key_hint, model_name,
           embedding_model_name, organization_id, custom_headers, purpose,
           is_chat_default, is_embeddings_default, status, last_test_at,
           last_success_at, last_error, timeout_seconds, max_retries,
           requests_per_minute, fallback_enabled, is_archived,
           created_at, updated_at
    FROM ai_providers
"""


# --------------------------------------------------------------------------- #
# CRUD
# --------------------------------------------------------------------------- #
@router.get("/providers")
def list_providers(user: CurrentUserDep = None, db: DbDep = None):
    require_super_admin(user)
    rows = db.execute(text(_SELECT + " ORDER BY created_at")).mappings().all()
    return {"providers": [_public(r) for r in rows],
            "status": ai_service.describe(db)}


@router.post("/providers", status_code=201)
def create_provider(payload: ProviderIn, request: Request,
                    user: CurrentUserDep = None, db: DbDep = None):
    require_super_admin(user)
    row = db.execute(
        text(
            """
            INSERT INTO ai_providers
              (name, base_url, api_key_encrypted, api_key_hint, model_name,
               embedding_model_name, organization_id, custom_headers, purpose,
               timeout_seconds, max_retries, requests_per_minute, fallback_enabled,
               created_by)
            VALUES (:name, :base, :enc, :hint, :model, :emb, :org, :headers,
                    :purpose, :timeout, :retries, :rpm, :fallback, :uid)
            RETURNING id
            """
        ),
        {
            "name": payload.name.strip(),
            "base": payload.base_url,
            "enc": encrypt_secret(payload.api_key) if payload.api_key else None,
            "hint": mask_secret(payload.api_key) if payload.api_key else None,
            "model": payload.model_name,
            "emb": payload.embedding_model_name,
            "org": payload.organization_id,
            "headers": json.dumps(payload.custom_headers),
            "purpose": payload.purpose,
            "timeout": payload.timeout_seconds,
            "retries": payload.max_retries,
            "rpm": payload.requests_per_minute,
            "fallback": payload.fallback_enabled,
            "uid": user.id,
        },
    ).first()
    registry.invalidate()
    audit(db, actor_id=user.id, action="ai.provider.create",
          entity_type="ai_provider", entity_id=str(row.id), request_ip=_ip(request),
          after={"name": payload.name, "base_url": payload.base_url,
                 "model": payload.model_name})  # never the key
    return {"provider": _public(db.execute(
        text(_SELECT + " WHERE id = :i"), {"i": str(row.id)}).mappings().first())}


@router.patch("/providers/{provider_id}")
def update_provider(provider_id: str, payload: ProviderPatch, request: Request,
                    user: CurrentUserDep = None, db: DbDep = None):
    require_super_admin(user)
    current = db.execute(
        text(_SELECT + " WHERE id = :i"), {"i": provider_id}
    ).mappings().first()
    if not current:
        raise NotFoundError("Provider not found")

    fields: dict[str, Any] = {}
    if payload.name is not None:
        fields["name"] = payload.name.strip()
    if payload.base_url is not None:
        if not payload.base_url.startswith(("http://", "https://")):
            raise ValidationAppError("base_url must start with http:// or https://")
        fields["base_url"] = payload.base_url.rstrip("/")
    if payload.clear_api_key:
        fields["api_key_encrypted"] = None
        fields["api_key_hint"] = None
    elif payload.api_key is not None:
        fields["api_key_encrypted"] = encrypt_secret(payload.api_key)
        fields["api_key_hint"] = mask_secret(payload.api_key)
    for f in ("model_name", "embedding_model_name", "organization_id", "purpose",
              "timeout_seconds", "max_retries", "requests_per_minute", "fallback_enabled"):
        val = getattr(payload, f)
        if val is not None:
            fields[f] = val
    if payload.custom_headers is not None:
        fields["custom_headers"] = json.dumps(payload.custom_headers)
    if not fields:
        return {"provider": _public(current)}

    # key rotation: new ciphertext replaces old immediately
    sets = ", ".join(f"{k} = :{k}" for k in fields)
    db.execute(
        text(f"UPDATE ai_providers SET {sets}, updated_at = now() WHERE id = :id"),
        {**fields, "id": provider_id},
    )
    registry.invalidate()
    audit(db, actor_id=user.id, action="ai.provider.update",
          entity_type="ai_provider", entity_id=provider_id, request_ip=_ip(request),
          before={"name": current["name"], "base_url": current["base_url"]},
          after={k: v for k, v in fields.items() if k != "api_key_encrypted"})
    return {"provider": _public(db.execute(
        text(_SELECT + " WHERE id = :i"), {"i": provider_id}).mappings().first())}


@router.delete("/providers/{provider_id}")
def archive_provider(provider_id: str, request: Request,
                     user: CurrentUserDep = None, db: DbDep = None):
    """Soft-delete (archive) so historical usage rows keep referential integrity."""
    require_super_admin(user)
    row = db.execute(
        text("SELECT id, name FROM ai_providers WHERE id = :i"), {"i": provider_id}
    ).first()
    if not row:
        raise NotFoundError("Provider not found")
    db.execute(
        text(
            "UPDATE ai_providers SET is_archived = true, is_chat_default = false, "
            "is_embeddings_default = false, updated_at = now() WHERE id = :i"
        ),
        {"i": provider_id},
    )
    registry.invalidate()
    audit(db, actor_id=user.id, action="ai.provider.archive",
          entity_type="ai_provider", entity_id=provider_id, request_ip=_ip(request),
          before={"name": row.name})
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Activation & testing
# --------------------------------------------------------------------------- #
@router.post("/providers/{provider_id}/activate")
def activate_provider(provider_id: str, request: Request,
                      user: CurrentUserDep = None, db: DbDep = None):
    """Make this provider the default for its capabilities (chat and/or embeddings).
    The application picks it up on the next request — zero code changes."""
    require_super_admin(user)
    row = db.execute(
        text("SELECT id, name, purpose, model_name, embedding_model_name FROM ai_providers "
             "WHERE id = :i AND is_archived = false"),
        {"i": provider_id},
    ).mappings().first()
    if not row:
        raise NotFoundError("Provider not found")
    if row["purpose"] in ("chat", "both"):
        if not row["model_name"]:
            raise ValidationAppError("Set a chat model before activating for chat")
        db.execute(
            text("UPDATE ai_providers SET is_chat_default = false WHERE purpose IN ('chat','both')")
        )
        db.execute(
            text("UPDATE ai_providers SET is_chat_default = true, updated_at = now() "
                 "WHERE id = :i"),
            {"i": provider_id},
        )
    if row["purpose"] in ("embeddings", "both"):
        if not row["embedding_model_name"]:
            raise ValidationAppError(
                "Set an embedding model before activating for embeddings "
                "(or set purpose=chat to use this provider only for chat)"
            )
        db.execute(
            text("UPDATE ai_providers SET is_embeddings_default = false "
                 "WHERE purpose IN ('embeddings','both')")
        )
        db.execute(
            text("UPDATE ai_providers SET is_embeddings_default = true, updated_at = now() "
                 "WHERE id = :i"),
            {"i": provider_id},
        )
    registry.invalidate()
    audit(db, actor_id=user.id, action="ai.provider.activate",
          entity_type="ai_provider", entity_id=provider_id, request_ip=_ip(request),
          after={"name": row["name"]})
    return {"ok": True, "status": ai_service.describe(db)}


@router.post("/providers/{provider_id}/deactivate")
def deactivate_provider(provider_id: str, request: Request,
                        user: CurrentUserDep = None, db: DbDep = None):
    """Turn off a provider without archiving it. With no active provider the
    app returns to clearly-badged Local heuristic mode."""
    require_super_admin(user)
    row = db.execute(
        text("SELECT id, name FROM ai_providers WHERE id = :i"), {"i": provider_id}
    ).first()
    if not row:
        raise NotFoundError("Provider not found")
    db.execute(
        text(
            "UPDATE ai_providers SET is_chat_default = false, "
            "is_embeddings_default = false, updated_at = now() WHERE id = :i"
        ),
        {"i": provider_id},
    )
    registry.invalidate()
    audit(db, actor_id=user.id, action="ai.provider.deactivate",
          entity_type="ai_provider", entity_id=provider_id, request_ip=_ip(request),
          before={"name": row.name})
    return {"ok": True, "status": ai_service.describe(db)}


@router.post("/providers/{provider_id}/test")
def test_provider(provider_id: str, body: dict | None = None,
                  user: CurrentUserDep = None, db: DbDep = None):
    """Test connection (credentials + endpoint reachability)."""
    require_super_admin(user)
    body = body or {}
    kind = body.get("kind", "connection")  # connection | model
    row = db.execute(
        text(_SELECT + " WHERE id = :i"), {"i": provider_id}
    ).mappings().first()
    if not row:
        raise NotFoundError("Provider not found")
    if not row["api_key_encrypted"]:
        raise ValidationAppError("Add an API key before testing")
    try:
        key = decrypt_secret(row["api_key_encrypted"])
    except ValueError:
        raise ValidationAppError(
            "Stored API key could not be decrypted — re-enter it (possible key rotation)"
        )

    from ..services.ai.base import ProviderConfig
    from ..services.ai.openai_compat import OpenAICompatibleAdapter

    cfg = ProviderConfig(
        id=str(row["id"]), name=row["name"], base_url=row["base_url"], api_key=key,
        model=row["model_name"], embedding_model=row["embedding_model_name"],
        organization_id=row["organization_id"], custom_headers=row["custom_headers"] or {},
        purpose=row["purpose"], timeout_seconds=float(row["timeout_seconds"]),
        max_retries=int(row["max_retries"]),
    )
    adapter = OpenAICompatibleAdapter(cfg)

    if kind == "model" and cfg.model:
        try:
            res = adapter.chat(
                [{"role": "user", "content": "Reply with the single word: ok"}],
                max_tokens=5, temperature=0,
            )
            result = {"ok": True, "latency_ms": res.latency_ms,
                      "response": res.content.strip()[:200], "model": res.model}
        except Exception as exc:
            result = {"ok": False, "error": str(exc)}
    elif kind == "embeddings" or (kind == "connection" and cfg.embedding_model and not cfg.model):
        try:
            res = adapter.embeddings(["test query"])
            result = {"ok": True, "latency_ms": res.latency_ms,
                      "dimensions": len(res.embeddings[0]) if res.embeddings else 0,
                      "model": res.model}
        except Exception as exc:
            result = {"ok": False, "error": str(exc)}
    else:
        result = adapter.test_connection()

    # persist health
    status = "healthy" if result.get("ok") else "error"
    db.execute(
        text(
            "UPDATE ai_providers SET status = :s, last_test_at = now(), "
            "last_success_at = CASE WHEN :s = 'healthy' THEN now() ELSE last_success_at END, "
            "last_error = :e, updated_at = now() WHERE id = :i"
        ),
        {"s": status, "e": (result.get("error") or None), "i": provider_id},
    )
    registry.invalidate()
    if result.get("ok"):
        db.execute(
            text("UPDATE ai_providers SET last_success_at = last_test_at WHERE id = :i"),
            {"i": provider_id},
        )
    return result


@router.post("/providers/{provider_id}/test-model")
def test_model(provider_id: str, user: CurrentUserDep = None, db: DbDep = None):
    require_super_admin(user)
    return test_provider(provider_id, {"kind": "model"}, user, db)


@router.get("/status")
def ai_status(user: CurrentUserDep, db: DbDep):
    """Visible to all signed-in users so dashboards can badge the AI mode."""
    return ai_service.describe(db)


@router.get("/usage")
def usage(user: CurrentUserDep = None, db: DbDep = None):
    """Application-side usage only. No invented provider billing data."""
    require_roles("SUPER_ADMIN", "INSTITUTION_ADMIN")(user)
    inst = None if user.role == "SUPER_ADMIN" else user.institution_id
    return usage_rollup(db, inst)


@router.get("/usage/recent")
def usage_recent(user: CurrentUserDep = None, db: DbDep = None, limit: int = 50):
    require_roles("SUPER_ADMIN", "INSTITUTION_ADMIN")(user)
    inst = None if user.role == "SUPER_ADMIN" else user.institution_id
    clause = "WHERE institution_id = :inst" if inst else ""
    rows = db.execute(
        text(
            f"""
            SELECT id, operation, model, prompt_tokens, completion_tokens, total_tokens,
                   latency_ms, success, error_message, estimated_cost, created_at,
                   provider_id
            FROM ai_usage {clause}
            ORDER BY created_at DESC LIMIT :lim
            """
        ),
        {"inst": inst, "lim": min(limit, 200)},
    ).mappings().all()
    return {"events": [
        {**{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dict(r).items()}}
        for r in rows
    ]}


def _ip(request: Request | None) -> str | None:
    return request.client.host if request and request.client else None
