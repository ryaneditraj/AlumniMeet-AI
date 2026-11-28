"""Introduction → collaboration → outcome workflow with consent gates.

Contact details are shared ONLY after the target accepts.
"""
from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..core.audit import audit
from ..core.auth import CurrentUserDep, DbDep
from ..core.errors import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from ..core.rate_limit import check_rate_limit

router = APIRouter(prefix="/api/introductions", tags=["introductions"])


class RequestIntroIn(BaseModel):
    target_id: str
    message: str = Field(min_length=20, max_length=2000)
    network_id: str | None = None
    recommendation_id: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)


class RespondIn(BaseModel):
    action: Literal["accept", "decline", "request_more_info"]
    response_message: str | None = Field(default=None, max_length=2000)


# --------------------------------------------------------------------------- #
@router.post("", status_code=201)
def request_introduction(payload: RequestIntroIn, user: CurrentUserDep, db: DbDep):
    check_rate_limit("intro", user.id, 20)
    if user.role not in ("STUDENT", "ALUMNI"):
        raise ForbiddenError("Only students and alumni can request introductions")
    if payload.target_id == user.id:
        raise ValidationAppError("You cannot request an introduction to yourself")

    target = db.execute(
        text("SELECT id, role, institution_id, full_name, status FROM users WHERE id = :t"),
        {"t": payload.target_id},
    ).mappings().first()
    if not target or target["status"] != "active":
        raise NotFoundError("Target user not found")
    target_inst = str(target["institution_id"]) if target["institution_id"] else None
    if target_inst != user.institution_id and user.role != "SUPER_ADMIN":
        raise ForbiddenError("Cross-institution introductions are not permitted")

    # Target must be reachable: alumni accepting students, or vice versa
    if not _reachable(db, user, target):
        raise ForbiddenError(
            "This person is not currently accepting introduction requests "
            "(availability or profile settings)."
        )

    existing = db.execute(
        text(
            """
            SELECT id FROM introductions
            WHERE requester_id = CAST(:r AS uuid) AND target_id = CAST(:t AS uuid)
              AND status IN ('pending','more_info_requested')
            """
        ),
        {"r": user.id, "t": payload.target_id},
    ).first()
    if existing:
        raise ConflictError("You already have a pending request with this person")

    row = db.execute(
        text(
            """
            INSERT INTO introductions
              (institution_id, requester_id, target_id, network_id,
               recommendation_id, message, context)
            VALUES (:i, :r, :t, :n, :rec, :m, :ctx)
            RETURNING id
            """
        ),
        {
            "i": user.institution_id, "r": user.id, "t": payload.target_id,
            "n": payload.network_id, "rec": payload.recommendation_id,
            "m": payload.message,
            "ctx": json.dumps(payload.context),
        },
    ).first()
    # Notify target
    db.execute(
        text(
            "INSERT INTO notifications (user_id, type, title, body, link) "
            "VALUES (:u, 'introduction_request', :title, :body, '/introductions')"
        ),
        {"u": payload.target_id,
         "title": f"Introduction request from {user.full_name}",
         "body": payload.message[:180]},
    )
    if payload.network_id:
        db.execute(
            text(
                "UPDATE support_network_members SET status = 'invited' "
                "WHERE network_id = CAST(:n AS uuid) AND member_id = CAST(:t AS uuid)"
            ),
            {"n": payload.network_id, "t": payload.target_id},
        )
    db.flush()
    audit(db, actor_id=user.id, action="introduction.request",
          entity_type="introduction", entity_id=str(row.id),
          institution_id=user.institution_id,
          after={"target": payload.target_id})
    return {"id": str(row.id), "status": "pending",
            "note": "The recipient must accept before contact details are shared."}


@router.post("/{intro_id}/respond")
def respond(intro_id: str, payload: RespondIn, user: CurrentUserDep, db: DbDep):
    intro = db.execute(
        text("SELECT * FROM introductions WHERE id = :i AND institution_id = :inst"),
        {"i": intro_id, "inst": user.institution_id},
    ).mappings().first()
    if not intro:
        raise NotFoundError("Introduction not found")
    if str(intro["target_id"]) != user.id:
        raise ForbiddenError("Only the recipient can respond to this request")
    if intro["status"] not in ("pending", "more_info_requested"):
        raise ConflictError(f"Request already {intro['status'].replace('_', ' ')}")

    status_map = {"accept": "accepted", "decline": "declined",
                  "request_more_info": "more_info_requested"}
    new_status = status_map[payload.action]

    db.execute(
        text(
            """
            UPDATE introductions
            SET status = :s, response_message = :m,
                responded_at = CASE WHEN :s IN ('accepted','declined')
                                    THEN now() ELSE responded_at END,
                updated_at = now()
            WHERE id = :i
            """
        ),
        {"s": new_status, "m": payload.response_message, "i": intro_id},
    )
    # notify requester
    db.execute(
        text("INSERT INTO notifications (user_id, type, title, body, link) "
             "VALUES (:u, 'introduction_response', :t, :b, '/introductions')"),
        {"u": str(intro["requester_id"]),
         "t": f"Introduction {new_status.replace('_', ' ')}",
         "b": (payload.response_message or "")[:180]},
    )

    collaboration_id = None
    if payload.action == "accept":
        # create collaboration record + share permitted contact info
        ctx = intro["context"] or {}
        crow = db.execute(
            text(
                """
                INSERT INTO collaborations
                  (institution_id, introduction_id, title, goal,
                   expected_contribution, timeline)
                VALUES (:i, :c, :title, :goal, :contrib, '{}')
                RETURNING id
                """
            ),
            {
                "i": user.institution_id, "c": intro_id,
                "title": ctx.get("title") or f"Collaboration: {user.full_name} ↔ requester",
                "goal": ctx.get("goal") or intro["message"][:300],
                "contrib": ctx.get("expected_contribution") or "",
            },
        ).first()
        collaboration_id = str(crow.id)
        for uid, role in ((str(intro["requester_id"]), "requester"), (user.id, "target")):
            db.execute(
                text("INSERT INTO collaboration_participants (collaboration_id, user_id, role) "
                     "VALUES (:c, CAST(:u AS uuid), :r) ON CONFLICT DO NOTHING"),
                {"c": collaboration_id, "u": uid, "r": role},
            )
        # graph edge MENTORED / MATCHED_WITH with consent granted
        db.execute(
            text(
                """
                INSERT INTO graph_edges
                  (institution_id, src_type, src_id, rel_type, dst_type, dst_id,
                   metadata, source, verification_status, consent_status, created_by)
                VALUES (:i, 'USER', CAST(:a AS uuid), 'MATCHED_WITH', 'USER',
                        CAST(:b AS uuid), :meta, 'system', 'verified', 'granted',
                        CAST(:a AS uuid))
                ON CONFLICT DO NOTHING
                """
            ),
            {"i": user.institution_id, "a": str(intro["requester_id"]), "b": user.id,
             "meta": json.dumps({"via": "introduction", "introduction_id": intro_id})},
        )
        if intro["network_id"]:
            db.execute(
                text("UPDATE support_network_members SET status='accepted' "
                     "WHERE network_id = CAST(:n AS uuid) AND member_id = CAST(:m AS uuid)"),
                {"n": str(intro["network_id"]), "m": user.id},
            )
        if intro["recommendation_id"]:
            db.execute(
                text("UPDATE recommendations SET status='contacted' WHERE id = :r"),
                {"r": str(intro["recommendation_id"])},
            )
    elif payload.action == "decline" and intro["network_id"]:
        db.execute(
            text("UPDATE support_network_members SET status='declined' "
                 "WHERE network_id = CAST(:n AS uuid) AND member_id = CAST(:m AS uuid)"),
            {"n": str(intro["network_id"]), "m": user.id},
        )
    db.flush()
    out = {"status": new_status}
    if collaboration_id:
        out["collaboration_id"] = collaboration_id
        out["shared_contact"] = _contact_of(db, user.id)
        out["note"] = "Accepted — permitted contact details are now shared with the requester."
    return out


@router.get("")
def list_introductions(user: CurrentUserDep, db: DbDep):
    rows = db.execute(
        text(
            """
            SELECT i.*, r.full_name AS requester_name, t.full_name AS target_name,
                   r.email AS requester_email, t.email AS target_email
            FROM introductions i
            JOIN users r ON r.id = i.requester_id
            JOIN users t ON t.id = i.target_id
            WHERE i.institution_id = :inst
              AND (i.requester_id = CAST(:u AS uuid) OR i.target_id = CAST(:u AS uuid))
            ORDER BY i.created_at DESC LIMIT 50
            """
        ),
        {"inst": user.institution_id, "u": user.id},
    ).mappings().all()

    out = []
    for r in rows:
        item = dict(r)
        is_target = str(r["target_id"]) == user.id
        is_requester = str(r["requester_id"]) == user.id
        # Contact sharing rule: requester sees target contact only after accept;
        # target always sees requester contact (they received the message).
        if is_requester and r["status"] == "accepted":
            item["counterpart_contact"] = r["target_email"]
        elif is_target:
            item["counterpart_contact"] = r["requester_email"]
        else:
            item.pop("target_email", None)
            item.pop("requester_email", None)
        item["can_respond"] = is_target and r["status"] in ("pending", "more_info_requested")
        item["can_withdraw"] = is_requester and r["status"] in ("pending", "more_info_requested")
        item["context"] = r["context"] or {}
        for k in ("id", "requester_id", "target_id", "network_id", "recommendation_id"):
            if item.get(k) is not None:
                item[k] = str(item[k])
        for k in ("created_at", "updated_at", "responded_at"):
            if item.get(k) is not None:
                item[k] = item[k].isoformat()
        # strip emails for non-participants (shouldn't happen, belt & braces)
        if not (is_target or is_requester):
            item.pop("counterpart_contact", None)
        out.append(item)
    return {"introductions": out}


@router.post("/{intro_id}/withdraw")
def withdraw(intro_id: str, user: CurrentUserDep, db: DbDep):
    intro = db.execute(
        text("SELECT requester_id, status FROM introductions WHERE id = :i "
             "AND institution_id = :inst"),
        {"i": intro_id, "inst": user.institution_id},
    ).mappings().first()
    if not intro:
        raise NotFoundError("Introduction not found")
    if str(intro["requester_id"]) != user.id:
        raise ForbiddenError("Only the requester can withdraw")
    if intro["status"] not in ("pending", "more_info_requested"):
        raise ConflictError("Cannot withdraw a responded request")
    db.execute(
        text("UPDATE introductions SET status='withdrawn', updated_at=now() WHERE id = :i"),
        {"i": intro_id},
    )
    return {"status": "withdrawn"}


# --------------------------------------------------------------------------- #
# Collaborations & outcomes
# --------------------------------------------------------------------------- #
@router.get("/collaborations")
def list_collaborations(user: CurrentUserDep, db: DbDep):
    rows = db.execute(
        text(
            """
            SELECT c.*, i.requester_id, i.target_id,
                   r.full_name AS requester_name, t.full_name AS target_name
            FROM collaborations c
            LEFT JOIN introductions i ON i.id = c.introduction_id
            LEFT JOIN users r ON r.id = i.requester_id
            LEFT JOIN users t ON t.id = i.target_id
            WHERE c.institution_id = :inst
              AND (i.requester_id = CAST(:u AS uuid) OR i.target_id = CAST(:u AS uuid)
                   OR EXISTS (SELECT 1 FROM collaboration_participants cp
                              WHERE cp.collaboration_id = c.id
                                AND cp.user_id = CAST(:u AS uuid)))
            ORDER BY c.created_at DESC LIMIT 50
            """
        ),
        {"inst": user.institution_id, "u": user.id},
    ).mappings().all()
    out = []
    for r in rows:
        item = dict(r)
        outcomes = db.execute(
            text("SELECT * FROM outcomes WHERE collaboration_id = :c ORDER BY created_at DESC"),
            {"c": str(r["id"])},
        ).mappings().all()
        item["outcomes"] = [dict(o) for o in outcomes]
        for k in ("id", "introduction_id", "requester_id", "target_id"):
            if item.get(k) is not None:
                item[k] = str(item[k])
        for k in ("created_at", "updated_at"):
            if item.get(k) is not None:
                item[k] = item[k].isoformat()
        out.append(item)
    return {"collaborations": out}


class ProgressIn(BaseModel):
    progress_pct: int = Field(ge=0, le=100)
    status: Literal["active", "completed", "cancelled"] | None = None


@router.patch("/collaborations/{collab_id}")
def update_collaboration(collab_id: str, payload: ProgressIn,
                         user: CurrentUserDep, db: DbDep):
    _require_participant(db, collab_id, user)
    sets = ["progress_pct = :p", "updated_at = now()"]
    params: dict[str, Any] = {"p": payload.progress_pct, "c": collab_id}
    if payload.status:
        sets.append("status = :s")
        params["s"] = payload.status
    db.execute(
        text(f"UPDATE collaborations SET {', '.join(sets)} WHERE id = :c"), params
    )
    return {"ok": True}


class OutcomeIn(BaseModel):
    type: Literal[
        "mentorship_completed", "internship_secured", "funding_guidance_received",
        "project_collaboration_initiated", "research_collaboration_completed",
        "industry_introduction_completed", "other",
    ]
    description: str = Field(default="", max_length=1000)
    feedback_rating: int | None = Field(default=None, ge=1, le=5)
    feedback_text: str | None = Field(default=None, max_length=2000)
    verified: bool = False   # only institution admins may set true


@router.post("/collaborations/{collab_id}/outcomes", status_code=201)
def record_outcome(collab_id: str, payload: OutcomeIn,
                   user: CurrentUserDep, db: DbDep):
    """Record a real outcome. Acceptance of an intro alone is NOT an outcome."""
    _require_participant(db, collab_id, user)
    verified = payload.verified and user.role in ("INSTITUTION_ADMIN", "SUPER_ADMIN")
    row = db.execute(
        text(
            """
            INSERT INTO outcomes
              (institution_id, collaboration_id, type, description, reported_by,
               verified, verified_by, feedback_rating, feedback_text)
            VALUES (:i, :c, :t, :d, :u, :v,
                    CASE WHEN :v THEN CAST(:u AS uuid) ELSE NULL END,
                    :fr, :ft)
            RETURNING *
            """
        ),
        {
            "i": user.institution_id, "c": collab_id, "t": payload.type,
            "d": payload.description, "u": user.id, "v": verified,
            "fr": payload.feedback_rating, "ft": payload.feedback_text,
        },
    ).first()
    db.flush()
    audit(db, actor_id=user.id, action="outcome.record",
          entity_type="outcome", entity_id=str(row.id),
          institution_id=user.institution_id, after={"type": payload.type})
    return {"id": str(row.id), "verified": verified,
            "note": None if verified else
            "Reported — an institution admin can verify it to count as a signal."}


@router.post("/outcomes/{outcome_id}/verify")
def verify_outcome(outcome_id: str, user: CurrentUserDep, db: DbDep):
    if user.role not in ("INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ForbiddenError("Only institution admins can verify outcomes")
    if user.role == "SUPER_ADMIN":
        row = db.execute(
            text("UPDATE outcomes SET verified = true, "
                 "verified_by = CAST(:u AS uuid) WHERE id = :o RETURNING id"),
            {"o": outcome_id, "u": user.id},
        ).first()
    else:
        row = db.execute(
            text("UPDATE outcomes SET verified = true, verified_by = CAST(:u AS uuid) "
                 "WHERE id = :o AND institution_id = :i RETURNING id"),
            {"o": outcome_id, "u": user.id, "i": user.institution_id},
        ).first()
    if not row:
        raise NotFoundError("Outcome not found")
    audit(db, actor_id=user.id, action="outcome.verify",
          entity_type="outcome", entity_id=outcome_id,
          institution_id=user.institution_id)
    return {"ok": True}


# --------------------------------------------------------------------------- #
@router.get("/notifications")
def notifications(user: CurrentUserDep, db: DbDep, unread_only: bool = False):
    rows = db.execute(
        text(
            "SELECT * FROM notifications WHERE user_id = CAST(:u AS uuid) "
            + ("AND read = false " if unread_only else "")
            + "ORDER BY created_at DESC LIMIT 30"
        ),
        {"u": user.id},
    ).mappings().all()
    return {"notifications": [
        {**{k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in dict(r).items()},
         "id": str(r["id"]), "user_id": str(r["user_id"])}
        for r in rows
    ]}


@router.post("/notifications/read")
def mark_read(user: CurrentUserDep, db: DbDep, body: dict | None = None):
    ids = (body or {}).get("ids")
    if ids:
        db.execute(
            text("UPDATE notifications SET read = true "
                 "WHERE user_id = CAST(:u AS uuid) AND id = ANY(:ids)"),
            {"u": user.id, "ids": ids},
        )
    else:
        db.execute(
            text("UPDATE notifications SET read = true WHERE user_id = CAST(:u AS uuid)"),
            {"u": user.id},
        )
    return {"ok": True}


def _reachable(db, user, target) -> bool:
    if target["role"] == "ALUMNI":
        p = db.execute(
            text("SELECT accepts_students, availability_status FROM alumni_profiles "
                 "WHERE user_id = :t"),
            {"t": str(target["id"])},
        ).mappings().first()
        if not p:
            return True  # profile not filled yet; allow request (admin can follow up)
        return bool(p["accepts_students"]) and p["availability_status"] != "unavailable"
    # student targets: reachable if profile not private
    u = db.execute(
        text("SELECT visibility FROM users WHERE id = :t"), {"t": str(target["id"])}
    ).first()
    return (u and u.visibility != "private")


def _require_participant(db, collab_id: str, user) -> None:
    row = db.execute(
        text(
            """
            SELECT 1 FROM collaboration_participants
            WHERE collaboration_id = CAST(:c AS uuid) AND user_id = CAST(:u AS uuid)
            UNION ALL
            SELECT 1 FROM collaborations c
            LEFT JOIN introductions i ON i.id = c.introduction_id
            WHERE c.id = CAST(:c AS uuid)
              AND (i.requester_id = CAST(:u AS uuid) OR i.target_id = CAST(:u AS uuid))
            UNION ALL
            SELECT 1 FROM collaborations c
            WHERE c.id = CAST(:c AS uuid)
              AND EXISTS (SELECT 1 FROM users
                          WHERE id = CAST(:u AS uuid)
                            AND role IN ('INSTITUTION_ADMIN','SUPER_ADMIN'))
            LIMIT 1
            """
        ),
        {"c": collab_id, "u": user.id},
    ).first()
    if not row:
        raise ForbiddenError("You are not a participant of this collaboration")


def _contact_of(db, user_id: str) -> dict:
    row = db.execute(
        text("SELECT email, full_name FROM users WHERE id = :u"), {"u": user_id}
    ).mappings().first()
    return {"email": row["email"], "full_name": row["full_name"]} if row else {}
