"""Matching APIs: conversational request interpretation, bidirectional
recommendations with grounded explanations, and network assembly."""
from __future__ import annotations

import json
from typing import Any, Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..core.audit import audit
from ..core.auth import CurrentUserDep, DbDep
from ..core.errors import ForbiddenError, NotFoundError, ValidationAppError
from ..core.rate_limit import check_rate_limit
from ..services.ai.service import ai_service
from ..services.matching.engine import MatchRequest, MatchingEngine
from ..services.network_assembly.engine import network_assembly_engine

router = APIRouter(prefix="/api/matching", tags=["matching"])
engine = MatchingEngine()


class InterpretIn(BaseModel):
    text: str = Field(min_length=3, max_length=4000)
    direction: Literal["student_to_alumni", "alumni_to_student"] = "student_to_alumni"


class ConfirmMatchIn(BaseModel):
    request_id: str | None = None
    text: str | None = Field(default=None, max_length=4000)
    intent: dict[str, Any] | None = None
    top_n: int = Field(default=10, ge=1, le=30)
    save_request: bool = True


class NetworkIn(BaseModel):
    request_id: str | None = None
    text: str | None = Field(default=None, max_length=4000)
    intent: dict[str, Any] | None = None
    max_members: int = Field(default=6, ge=2, le=10)


# --------------------------------------------------------------------------- #
# 1. Interpret natural language → structured intent (student edits/confirms)
# --------------------------------------------------------------------------- #
@router.post("/interpret")
def interpret(payload: InterpretIn, user: CurrentUserDep, db: DbDep,
              request: Request = None):
    check_rate_limit("ai", user.id, 60)
    if payload.direction == "student_to_alumni" and user.role not in ("STUDENT", "INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ForbiddenError("Student requests require a student account")
    if payload.direction == "alumni_to_student" and user.role not in ("ALUMNI", "INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ForbiddenError("Alumni discovery requires an alumni account")

    if payload.direction == "student_to_alumni":
        intent, mode = ai_service.extract_student_intent(
            db, payload.text, user_id=user.id, institution_id=user.institution_id)
    else:
        intent, mode = ai_service.extract_alumni_capabilities(
            db, payload.text, user_id=user.id, institution_id=user.institution_id)
    return {
        "intent": intent.model_dump(),
        "mode": mode,
        "raw_text": payload.text,
        "note": "Edit anything that looks wrong, then confirm to run matching. "
                "Nothing is stored until you confirm.",
    }


# --------------------------------------------------------------------------- #
# 2. Confirm → run matching pipeline → persisted recommendations
# --------------------------------------------------------------------------- #
@router.post("/run")
def run_matching(payload: ConfirmMatchIn, user: CurrentUserDep, db: DbDep,
                 request: Request = None):
    check_rate_limit("ai", user.id, 40)
    raw_text, intent_dict, request_id = _resolve_inputs(db, user, payload)

    from ..services.ai.service import ExtractedIntent, _sanitize_intent

    if payload.intent:
        intent = _sanitize_intent(payload.intent)
    elif user.role == "ALUMNI":
        # Alumni offering → map capabilities into a match intent (same pipeline)
        caps, _ = ai_service.extract_alumni_capabilities(
            db, raw_text, user_id=user.id, institution_id=user.institution_id)
        intent = ExtractedIntent(
            need_types=[t for t in caps.capabilities if t in
                        {"mentorship", "internship", "project_review",
                         "technical_guidance", "career_advice", "funding_advice"}],
            domains=caps.domains,
            skills_required=caps.skills,
            goals=caps.interests,
            keywords=caps.skills[:8] or caps.domains[:8],
        )
        if not intent.need_types:
            intent.need_types = ["mentorship"]
    else:
        intent, _ = ai_service.extract_student_intent(
            db, raw_text, user_id=user.id, institution_id=user.institution_id)

    direction: Literal["student_to_alumni", "alumni_to_student"] = (
        "alumni_to_student" if user.role == "ALUMNI" else "student_to_alumni"
    )

    if payload.save_request and direction == "student_to_alumni":
        request_id = _save_student_request(db, user, raw_text, intent)

    match_req = MatchRequest(
        direction=direction, subject_id=user.id,
        institution_id=user.institution_id, intent=intent, raw_text=raw_text,
    )
    candidates = engine.match(db, match_req, top_n=payload.top_n, user_id=user.id)

    # Generate grounded explanations (LLM rephrases signals only)
    explained = []
    for c in candidates:
        explanation = ai_service.explain_recommendation(
            db, subject_name=user.full_name, candidate_name=c.name,
            breakdown=c.breakdown, signals=c.signals, request_text=raw_text,
            user_id=user.id, institution_id=user.institution_id,
        )
        explained.append({
            "user_id": c.user_id, "name": c.name, "role": c.role,
            "score": c.score, "breakdown": c.breakdown, "signals": c.signals,
            "explanation": explanation, "meta": c.meta,
        })
        _persist_recommendation(db, user, request_id, direction, c)

    if request_id and direction == "student_to_alumni":
        db.execute(
            text("UPDATE student_requests SET status='matched', updated_at=now() WHERE id=:i"),
            {"i": request_id},
        )
    db.flush()
    return {
        "request_id": request_id,
        "direction": direction,
        "intent": intent.model_dump(),
        "recommendations": explained,
        "mode": ai_service.mode(db),
        "weights": engine_weights(),
    }


def engine_weights() -> dict[str, float]:
    from ..services.matching.engine import WEIGHTS
    return WEIGHTS


# --------------------------------------------------------------------------- #
# 3. Network assembly (signature feature)
# --------------------------------------------------------------------------- #
@router.post("/network")
def assemble_network(payload: NetworkIn, user: CurrentUserDep, db: DbDep):
    check_rate_limit("ai", user.id, 20)
    if user.role not in ("STUDENT", "INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ForbiddenError("Support networks are assembled for students")
    raw_text, intent_dict, request_id = _resolve_inputs(db, user, payload)
    from ..services.ai.service import _sanitize_intent

    intent = _sanitize_intent(intent_dict) if intent_dict else None
    if intent is None:
        intent, _ = ai_service.extract_student_intent(
            db, raw_text, user_id=user.id, institution_id=user.institution_id)

    net = network_assembly_engine.assemble(
        db, subject_id=user.id, institution_id=user.institution_id,
        intent=intent, raw_text=raw_text, max_members=payload.max_members,
    )
    data = net.to_dict()

    # Persist network (proposed state — nobody contacted yet)
    nrow = db.execute(
        text(
            """
            INSERT INTO support_networks
              (institution_id, request_id, student_id, title, summary,
               requirements, coverage_pct, created_by_mode)
            VALUES (:i, :r, :s, :t, :sum, :req, :cov, :mode)
            RETURNING id
            """
        ),
        {
            "i": user.institution_id,
            "r": request_id,
            "s": user.id,
            "t": data["title"],
            "sum": data["summary"],
            "req": json.dumps(data["requirements"]),
            "cov": data["coverage_pct"],
            "mode": data["mode"],
        },
    ).first()
    for m in data["members"]:
        db.execute(
            text(
                """
                INSERT INTO support_network_members
                  (network_id, member_id, role, rationale, contribution, score)
                VALUES (:n, :m, :role, :rat, :con, :score)
                ON CONFLICT DO NOTHING
                """
            ),
            {"n": str(nrow.id), "m": m["user_id"], "role": m["role"],
             "rat": m["rationale"], "con": m["contribution"], "score": m["score"]},
        )
    db.flush()
    data["network_id"] = str(nrow.id)
    data["status"] = "proposed"
    data["next_step"] = ("Confirm the network to send introduction requests — "
                         "each member must consent before contact details are shared.")
    return data


@router.get("/networks")
def list_networks(user: CurrentUserDep, db: DbDep):
    rows = db.execute(
        text(
            """
            SELECT n.*, s.full_name AS student_name
            FROM support_networks n JOIN users s ON s.id = n.student_id
            WHERE n.institution_id = :i
              AND (n.student_id = CAST(:uid AS uuid)
                   OR EXISTS (SELECT 1 FROM support_network_members m
                              WHERE m.network_id = n.id
                                AND m.member_id = CAST(:uid AS uuid)))
            ORDER BY n.created_at DESC LIMIT 50
            """
        ),
        {"i": user.institution_id, "uid": user.id},
    ).mappings().all()
    out = []
    for r in rows:
        item = dict(r)
        item["id"] = str(item["id"])
        item["request_id"] = str(item["request_id"]) if item["request_id"] else None
        item["student_id"] = str(item["student_id"])
        members = db.execute(
            text(
                """
                SELECT m.*, u.full_name, u.role
                FROM support_network_members m JOIN users u ON u.id = m.member_id
                WHERE m.network_id = :n
                """
            ),
            {"n": item["id"]},
        ).mappings().all()
        item["members"] = [{**dict(m), "id": str(m["id"]), "member_id": str(m["member_id"]),
                            "network_id": item["id"]} for m in members]
        out.append(item)
    return {"networks": out}


@router.get("/networks/{network_id}")
def get_network(network_id: str, user: CurrentUserDep, db: DbDep):
    r = db.execute(
        text("SELECT * FROM support_networks WHERE id = :n AND institution_id = :i"),
        {"n": network_id, "i": user.institution_id},
    ).mappings().first()
    if not r:
        raise NotFoundError("Network not found")
    item = dict(r)
    members = db.execute(
        text(
            """
            SELECT m.*, u.full_name, u.role
            FROM support_network_members m JOIN users u ON u.id = m.member_id
            WHERE m.network_id = :n
            ORDER BY m.score DESC
            """
        ),
        {"n": network_id},
    ).mappings().all()
    item["members"] = [dict(m) for m in members]
    return item


# --------------------------------------------------------------------------- #
# Discovery feeds
# --------------------------------------------------------------------------- #
@router.get("/recommendations")
def my_recommendations(user: CurrentUserDep, db: DbDep):
    rows = db.execute(
        text(
            """
            SELECT r.*, u.full_name AS candidate_name, u.role AS candidate_role,
                   c.full_name AS requester_name, sr.raw_text AS request_text
            FROM recommendations r
            JOIN users u ON u.id = r.candidate_id
            LEFT JOIN users c ON c.id = r.subject_id
            LEFT JOIN student_requests sr ON sr.id = r.request_id
            WHERE r.institution_id = :i AND r.subject_id = CAST(:u AS uuid)
            ORDER BY r.created_at DESC LIMIT 50
            """
        ),
        {"i": user.institution_id, "u": user.id},
    ).mappings().all()
    return {"recommendations": [_rec(r) for r in rows]}


@router.get("/incoming-requests")
def incoming_requests(user: CurrentUserDep, db: DbDep):
    """Students' requests relevant to this user (alumni dashboard feed)."""
    if user.role not in ("ALUMNI", "INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ForbiddenError("Alumni-only view")
    # Event-triggered: match recent student requests against this alumnus's profile
    rows = db.execute(
        text(
            """
            SELECT sr.id, sr.raw_text, sr.intent, sr.created_at,
                   u.full_name AS student_name, u.id AS student_id
            FROM student_requests sr
            JOIN users u ON u.id = sr.student_id
            WHERE sr.institution_id = :i
              AND sr.status IN ('confirmed','matched')
              AND sr.student_id <> CAST(:u AS uuid)
            ORDER BY sr.created_at DESC LIMIT 25
            """
        ),
        {"i": user.institution_id, "u": user.id},
    ).mappings().all()

    from ..services.ai.service import _sanitize_intent

    profile = db.execute(
        text("SELECT skills, can_provide, professional_interests, opt_out_categories "
             "FROM alumni_profiles WHERE user_id = :u"),
        {"u": user.id},
    ).mappings().first()
    if not profile:
        return {"requests": []}
    have = {str(x).lower() for x in (profile["can_provide"] or [])} | \
           {str(x).lower() for x in (profile["skills"] or []) if isinstance(x, str)} | \
           {str(x.get("name", "")).lower() for x in (profile["skills"] or []) if isinstance(x, dict)}
    opt_out = {str(o).lower() for o in (profile["opt_out_categories"] or [])}

    out = []
    for r in rows:
        intent = _sanitize_intent(r["intent"] or {})
        terms = {t.lower() for t in intent.domains + intent.skills_required + intent.keywords}
        terms |= {n.lower() for n in intent.need_types}
        if opt_out and terms & opt_out:
            continue
        overlap = terms & have
        if not overlap:
            # weak relevance: still show, ranked lower
            score = 0.2
        else:
            score = min(1.0, 0.5 + 0.5 * len(overlap) / max(len(terms), 1))
        out.append({
            "request_id": str(r["id"]),
            "raw_text": r["raw_text"],
            "intent": intent.model_dump(),
            "student_name": r["student_name"],
            "student_id": str(r["student_id"]),
            "created_at": r["created_at"].isoformat(),
            "relevance": round(score, 3),
            "matched_terms": sorted(overlap)[:6],
        })
    out.sort(key=lambda x: -x["relevance"])
    return {"requests": out}


@router.post("/requests/{request_id}/save")
def save_student_request(request_id: str, payload: dict, user: CurrentUserDep, db: DbDep):
    row = db.execute(
        text("SELECT * FROM student_requests WHERE id = :r AND student_id = CAST(:u AS uuid)"),
        {"r": request_id, "u": user.id},
    ).mappings().first()
    if not row:
        raise NotFoundError("Request not found")
    intent = payload.get("intent") or {}
    db.execute(
        text("UPDATE student_requests SET intent = :n, updated_at = now() WHERE id = :r"),
        {"n": json.dumps(intent), "r": request_id},
    )
    return {"ok": True}


@router.get("/requests")
def list_my_requests(user: CurrentUserDep, db: DbDep):
    rows = db.execute(
        text(
            """
            SELECT id, raw_text, intent, mode, status, created_at
            FROM student_requests
            WHERE student_id = CAST(:u AS uuid) AND institution_id = :i
            ORDER BY created_at DESC LIMIT 30
            """
        ),
        {"u": user.id, "i": user.institution_id},
    ).mappings().all()
    return {"requests": [
        {**{k: (v.isoformat() if hasattr(v, "isoformat") else v)
            for k, v in dict(r).items()}, "id": str(r["id"])}
        for r in rows
    ]}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _resolve_inputs(db, user, payload) -> tuple[str, dict | None, str | None]:
    if payload.request_id:
        row = db.execute(
            text("SELECT raw_text, intent FROM student_requests "
                 "WHERE id = :r AND institution_id = :i"),
            {"r": payload.request_id, "i": user.institution_id},
        ).mappings().first()
        if not row:
            raise NotFoundError("Request not found")
        return row["raw_text"], row["intent"], payload.request_id
    if not payload.text:
        raise ValidationAppError("Provide text or request_id")
    return payload.text, payload.intent, None


def _save_student_request(db, user, raw_text: str, intent) -> str:
    row = db.execute(
        text(
            """
            INSERT INTO student_requests (institution_id, student_id, raw_text, intent, mode)
            VALUES (:i, :u, :t, :n, :m)
            RETURNING id
            """
        ),
        {"i": user.institution_id, "u": user.id, "t": raw_text,
         "n": json.dumps(intent.model_dump()), "m": ai_service.mode(db)},
    ).first()
    db.flush()
    return str(row.id)


def _persist_recommendation(db, user, request_id, direction, c) -> None:
    if not request_id:
        return
    db.execute(
        text(
            """
            INSERT INTO recommendations
              (institution_id, request_id, direction, subject_id, candidate_id,
               score, score_breakdown, explanation, signals)
            VALUES (:i, :r, :d, :s, :c, :sc, :sb, :ex, :sg)
            ON CONFLICT (request_id, candidate_id) DO UPDATE SET
              score = EXCLUDED.score, score_breakdown = EXCLUDED.score_breakdown,
              signals = EXCLUDED.signals, created_at = now()
            """
        ),
        {"i": user.institution_id, "r": request_id, "d": direction,
         "s": user.id, "c": c.user_id, "sc": c.score,
         "sb": json.dumps(c.breakdown), "ex": "", "sg": json.dumps(c.signals)},
    )


def _rec(r) -> dict:
    item = dict(r)
    for k in ("id", "request_id", "subject_id", "candidate_id"):
        if item.get(k) is not None:
            item[k] = str(item[k])
    for k in ("created_at",):
        if item.get(k) is not None:
            item[k] = item[k].isoformat()
    return item
