"""Opportunities CRUD + proactive discovery (event-triggered matching)."""
from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..core.audit import audit
from ..core.auth import CurrentUserDep, DbDep, require_roles
from ..core.errors import ForbiddenError, NotFoundError, ValidationAppError
from ..services.ai.service import ai_service

router = APIRouter(prefix="/api/opportunities", tags=["opportunities"])


class OpportunityIn(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    summary: str = Field(min_length=10, max_length=600)
    description: str = Field(default="", max_length=8000)
    type: Literal["mentorship", "internship", "research", "collaboration",
                  "funding", "job", "event", "other"]
    domain: str = Field(default="", max_length=80)
    skills_required: list[str] = Field(default_factory=list)
    location: str = Field(default="", max_length=120)
    expires_at: str | None = None


_SELECT = """
    SELECT o.*, u.full_name AS publisher_name,
           (SELECT count(*) FROM recommendations r WHERE r.request_id IS NULL) AS dummy
    FROM opportunities o JOIN users u ON u.id = o.publisher_id
"""


@router.get("")
def list_opportunities(user: CurrentUserDep, db: DbDep,
                       mine: bool = False, type: str | None = None,
                       q: str | None = None, active_only: bool = True):
    clauses = ["o.institution_id = :i"]
    params: dict[str, Any] = {"i": user.institution_id}
    if mine:
        clauses.append("o.publisher_id = CAST(:u AS uuid)")
        params["u"] = user.id
    if active_only:
        clauses.append("o.is_active = true")
    if type:
        clauses.append("o.type = :t")
        params["t"] = type
    if q:
        clauses.append("(o.title ILIKE '%' || :q || '%' OR o.summary ILIKE '%' || :q || '%')")
        params["q"] = q
    rows = db.execute(
        text(_SELECT + " WHERE " + " AND ".join(clauses) + " ORDER BY o.created_at DESC LIMIT 100"),
        params,
    ).mappings().all()
    return {"opportunities": [_pub(r) for r in rows]}


@router.get("/{opp_id}")
def get_opportunity(opp_id: str, user: CurrentUserDep, db: DbDep):
    r = db.execute(
        text(_SELECT + " WHERE o.id = :id AND o.institution_id = :i"),
        {"id": opp_id, "i": user.institution_id},
    ).mappings().first()
    if not r:
        raise NotFoundError("Opportunity not found")
    out = _pub(r)
    out["description"] = r["description"]
    out["is_publisher"] = str(r["publisher_id"]) == user.id
    return out


@router.post("", status_code=201)
def create_opportunity(payload: OpportunityIn, user: CurrentUserDep, db: DbDep):
    if user.role not in ("ALUMNI", "INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ForbiddenError("Publishing opportunities requires an alumni or admin account")
    row = db.execute(
        text(
            """
            INSERT INTO opportunities
              (institution_id, publisher_id, title, summary, description, type,
               domain, skills_required, location, expires_at)
            VALUES (:i, :u, :t, :s, :d, :ty, :dom, :sk, :loc,
                    CASE WHEN :exp IS NULL THEN NULL ELSE CAST(:exp AS timestamptz) END)
            RETURNING id
            """
        ),
        {
            "i": user.institution_id, "u": user.id, "t": payload.title,
            "s": payload.summary, "d": payload.description, "ty": payload.type,
            "dom": payload.domain, "sk": json.dumps(payload.skills_required),
            "loc": payload.location, "exp": payload.expires_at,
        },
    ).first()
    # graph edge PUBLISHED
    db.execute(
        text(
            """
            INSERT INTO graph_edges
              (institution_id, src_type, src_id, rel_type, dst_type, dst_id,
               source, verification_status, created_by)
            VALUES (:i, 'ALUMNI', CAST(:u AS uuid), 'PUBLISHED', 'OPPORTUNITY',
                    CAST(:o AS uuid), 'user', 'verified', CAST(:u AS uuid))
            ON CONFLICT DO NOTHING
            """
        ),
        {"i": user.institution_id, "u": user.id, "o": str(row.id)},
    )
    db.flush()

    # Proactive discovery: notify matching students (event-triggered)
    discovered = _discover_students_for(db, user.institution_id, str(row.id))
    audit(db, actor_id=user.id, action="opportunity.create",
          entity_type="opportunity", entity_id=str(row.id),
          institution_id=user.institution_id, after={"title": payload.title})
    return {"id": str(row.id), "discovered_students": discovered,
            "note": f"Notified {discovered} students whose goals match this opportunity."}


@router.patch("/{opp_id}")
def update_opportunity(opp_id: str, payload: dict, user: CurrentUserDep, db: DbDep):
    r = db.execute(
        text("SELECT publisher_id FROM opportunities WHERE id = :o AND institution_id = :i"),
        {"o": opp_id, "i": user.institution_id},
    ).first()
    if not r:
        raise NotFoundError("Opportunity not found")
    if str(r.publisher_id) != user.id and user.role not in ("INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ForbiddenError("Only the publisher or an admin can edit this opportunity")
    allowed = {k: v for k, v in payload.items() if k in
               ("title", "summary", "description", "type", "domain",
                "skills_required", "location", "is_active", "expires_at")}
    if not allowed:
        raise ValidationAppError("No valid fields to update")
    if "skills_required" in allowed:
        allowed["skills_required"] = json.dumps(allowed["skills_required"])
    if allowed.get("is_active") is False:
        # deactivate → stop recommending; notify nobody new
        pass
    sets = ", ".join(f"{k} = :{k}" for k in allowed)
    db.execute(
        text(f"UPDATE opportunities SET {sets}, updated_at = now() WHERE id = :o"),
        {**allowed, "o": opp_id},
    )
    # re-run discovery when an opportunity is reactivated/updated
    if allowed.get("is_active") or allowed.get("skills_required") or allowed.get("domain"):
        _discover_students_for(db, user.institution_id, opp_id)
    return {"ok": True}


@router.delete("/{opp_id}")
def delete_opportunity(opp_id: str, user: CurrentUserDep, db: DbDep):
    r = db.execute(
        text("SELECT publisher_id FROM opportunities WHERE id = :o AND institution_id = :i"),
        {"o": opp_id, "i": user.institution_id},
    ).first()
    if not r:
        raise NotFoundError("Opportunity not found")
    if str(r.publisher_id) != user.id and user.role not in ("INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ForbiddenError("Only the publisher or an admin can delete this opportunity")
    db.execute(
        text("DELETE FROM graph_edges WHERE dst_type = 'OPPORTUNITY' "
             "AND dst_id = CAST(:o AS uuid)"), {"o": opp_id},
    )
    db.execute(text("DELETE FROM opportunities WHERE id = :o"), {"o": opp_id})
    return {"ok": True}


# --------------------------------------------------------------------------- #
# Proactive discovery (event-triggered, no autonomous agents)
# --------------------------------------------------------------------------- #
def _discover_students_for(db, institution_id: str, opp_id: str) -> int:
    opp = db.execute(
        text("SELECT title, summary, domain, skills_required FROM opportunities WHERE id = :o"),
        {"o": opp_id},
    ).mappings().first()
    if not opp:
        return 0
    terms = " ".join(
        [opp["title"], opp["summary"], str(opp["domain"] or "")]
        + [str(s) for s in (opp["skills_required"] or [])]
    ).lower()
    if not terms.strip():
        return 0
    students = db.execute(
        text(
            """
            SELECT sp.user_id, u.full_name, sp.goals, sp.interests, sp.support_needs
            FROM student_profiles sp JOIN users u ON u.id = sp.user_id
            WHERE sp.institution_id = :i AND u.status = 'active'
            """
        ),
        {"i": institution_id},
    ).mappings().all()
    notified = 0
    opp_words = {w for w in terms.split() if len(w) > 3}
    for s in students:
        own = " ".join(
            [str(x) for x in (s["goals"] or []) + (s["interests"] or [])
                             + (s["support_needs"] or [])]
        ).lower()
        if own and opp_words & set(own.split()):
            db.execute(
                text(
                    "INSERT INTO notifications (user_id, type, title, body, link) "
                    "VALUES (:u, 'opportunity', :t, :b, '/opportunities') "
                    "ON CONFLICT DO NOTHING"
                ),
                {"u": str(s["user_id"]), "t": f"New opportunity: {opp['title'][:80]}",
                 "b": opp["summary"][:180]},
            )
            notified += 1
    db.flush()
    return notified


def _pub(r) -> dict:
    item = {k: v for k, v in dict(r).items() if k != "dummy"}
    item["id"] = str(item["id"])
    item["publisher_id"] = str(item["publisher_id"])
    for k in ("created_at", "updated_at", "expires_at"):
        if item.get(k) is not None:
            item[k] = item[k].isoformat()
    return item
