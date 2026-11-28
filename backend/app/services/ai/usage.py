"""AIUsageTracker — application-side usage accounting.

Records requests, tokens (when the provider returns them), latency, errors and
model/provider. Estimated cost is stored ONLY when the administrator configured
pricing for that model — no provider-side billing data is ever invented.
"""
from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


def record_usage(
    db: Session,
    *,
    provider_id: str | None,
    operation: str,
    model: str | None,
    user_id: str | None = None,
    institution_id: str | None = None,
    prompt_tokens: int | None = None,
    completion_tokens: int | None = None,
    total_tokens: int | None = None,
    latency_ms: int | None = None,
    success: bool = True,
    error_message: str | None = None,
    estimated_cost: float | None = None,
) -> None:
    pid = None
    if provider_id and provider_id != "local":
        pid = provider_id
    db.execute(
        text(
            """
            INSERT INTO ai_usage
              (provider_id, operation, model, user_id, institution_id,
               prompt_tokens, completion_tokens, total_tokens, latency_ms,
               success, error_message, estimated_cost)
            VALUES (:pid, :op, :model, :uid, :inst, :pt, :ct, :tt, :lat,
                    :ok, :err, :cost)
            """
        ),
        {
            "pid": pid,
            "op": operation,
            "model": model,
            "uid": user_id,
            "inst": institution_id,
            "pt": prompt_tokens,
            "ct": completion_tokens,
            "tt": total_tokens,
            "lat": latency_ms,
            "ok": success,
            "err": (error_message or None) and error_message[:500],
            "cost": estimated_cost,
        },
    )
    db.flush()


def usage_rollup(db: Session, institution_id: str | None = None) -> dict[str, Any]:
    """Aggregated usage for dashboards. Only app-side numbers."""
    inst_clause = "AND institution_id = :inst" if institution_id else ""
    params = {"inst": institution_id} if institution_id else {}
    total = db.execute(
        text(
            f"""
            SELECT count(*) AS requests,
                   count(*) FILTER (WHERE success) AS successes,
                   count(*) FILTER (WHERE NOT success) AS errors,
                   coalesce(sum(total_tokens), 0) AS tokens,
                   coalesce(avg(latency_ms), 0) AS avg_latency_ms,
                   coalesce(sum(estimated_cost), 0) AS cost
            FROM ai_usage WHERE 1=1 {inst_clause}
            """
        ),
        params,
    ).mappings().one()
    by_model = db.execute(
        text(
            f"""
            SELECT coalesce(model, 'unknown') AS model, operation,
                   count(*) AS requests, coalesce(sum(total_tokens), 0) AS tokens,
                   coalesce(avg(latency_ms), 0) AS avg_latency_ms,
                   count(*) FILTER (WHERE NOT success) AS errors
            FROM ai_usage WHERE 1=1 {inst_clause}
            GROUP BY 1, 2 ORDER BY requests DESC LIMIT 50
            """
        ),
        params,
    ).mappings().all()
    by_day = db.execute(
        text(
            f"""
            SELECT date_trunc('day', created_at)::date AS day,
                   count(*) AS requests, coalesce(sum(total_tokens), 0) AS tokens
            FROM ai_usage WHERE 1=1 {inst_clause}
            GROUP BY 1 ORDER BY 1 DESC LIMIT 30
            """
        ),
        params,
    ).mappings().all()
    return {
        "total": dict(total),
        "by_model": [dict(r) for r in by_model],
        "by_day": [
            {**dict(r), "day": r["day"].isoformat() if r["day"] else None} for r in by_day
        ],
    }
