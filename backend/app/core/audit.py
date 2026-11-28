"""Audit logging for administrative and security-relevant actions."""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from .database import session_scope


def audit(
    db: Session,
    *,
    actor_id: str | None,
    action: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    institution_id: str | None = None,
    before: Any = None,
    after: Any = None,
    request_ip: str | None = None,
) -> None:
    """Append an audit record. Never logs secrets (callers must not pass them)."""
    db.execute(
        # imported lazily to avoid circular imports at module import time
        __import__("sqlalchemy").text(
            """
            INSERT INTO audit_logs
              (id, actor_id, action, entity_type, entity_id, institution_id,
               before_state, after_state, request_ip, created_at)
            VALUES (gen_random_uuid(), :actor_id, :action, :entity_type, :entity_id,
                    :institution_id, :before_state, :after_state, :request_ip, now())
            """
        ),
        {
            "actor_id": actor_id,
            "action": action,
            "entity_type": entity_type,
            "entity_id": entity_id,
            "institution_id": institution_id,
            "before_state": json.dumps(before, default=str) if before is not None else None,
            "after_state": json.dumps(after, default=str) if after is not None else None,
            "request_ip": request_ip,
        },
    )
    db.flush()


def audit_standalone(**kwargs) -> None:
    with session_scope() as db:
        audit(db, **kwargs)
