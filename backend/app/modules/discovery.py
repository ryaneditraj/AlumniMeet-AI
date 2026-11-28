"""Discovery feeds: alumni/student browsing and per-role dashboard aggregation."""
from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import text

from ..core.auth import CurrentUserDep, DbDep
from ..core.errors import ForbiddenError

router = APIRouter(prefix="/api/discovery", tags=["discovery"])


@router.get("/alumni")
def discover_alumni(user: CurrentUserDep, db: DbDep, q: str | None = None,
                    skill: str | None = None, limit: int = 24):
    clauses = ["ap.institution_id = :i", "u.status = 'active'",
               "u.visibility <> 'private'"]
    params: dict = {"i": user.institution_id, "lim": min(limit, 60)}
    if q:
        clauses.append(
            "(u.full_name ILIKE '%'||:q||'%' OR ap.current_org ILIKE '%'||:q||'%' "
            "OR ap.role_title ILIKE '%'||:q||'%' OR ap.industry ILIKE '%'||:q||'%')"
        )
        params["q"] = q
    if skill:
        clauses.append("(ap.skills::text ILIKE '%'||:sk||'%' "
                       "OR ap.can_provide::text ILIKE '%'||:sk||'%')")
        params["sk"] = skill
    rows = db.execute(
        text(
            f"""
            SELECT u.id::text, u.full_name, u.bio, ap.current_org, ap.role_title,
                   ap.industry, ap.department, ap.graduation_year, ap.skills,
                   ap.can_provide, ap.availability_status, ap.verified,
                   ap.available_hours_week, ap.professional_interests
            FROM alumni_profiles ap JOIN users u ON u.id = ap.user_id
            WHERE {' AND '.join(clauses)}
            ORDER BY ap.verified DESC, u.full_name
            LIMIT :lim
            """
        ),
        params,
    ).mappings().all()
    return {"alumni": [dict(r) for r in rows]}


@router.get("/students")
def discover_students(user: CurrentUserDep, db: DbDep, q: str | None = None,
                      limit: int = 24):
    if user.role not in ("ALUMNI", "INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ForbiddenError("Alumni-only discovery view")
    clauses = ["sp.institution_id = :i", "u.status = 'active'",
               "u.visibility <> 'private'"]
    params: dict = {"i": user.institution_id, "lim": min(limit, 60)}
    if q:
        clauses.append(
            "(u.full_name ILIKE '%'||:q||'%' OR sp.program ILIKE '%'||:q||'%' "
            "OR sp.goals::text ILIKE '%'||:q||'%' OR sp.interests::text ILIKE '%'||:q||'%')"
        )
        params["q"] = q
    rows = db.execute(
        text(
            f"""
            SELECT u.id::text, u.full_name, u.bio, sp.program, sp.department,
                   sp.graduation_year, sp.interests, sp.goals, sp.building,
                   sp.support_needs
            FROM student_profiles sp JOIN users u ON u.id = sp.user_id
            WHERE {' AND '.join(clauses)}
            ORDER BY u.full_name LIMIT :lim
            """
        ),
        params,
    ).mappings().all()
    return {"students": [dict(r) for r in rows]}


@router.get("/feed")
def dashboard_feed(user: CurrentUserDep, db: DbDep):
    """Aggregated dashboard data per role."""
    feed: dict = {}
    if user.role == "STUDENT":
        recs = db.execute(
            text(
                """
                SELECT r.id::text, r.score, r.explanation, r.signals,
                       r.created_at, u.full_name, u.role, ap.current_org
                FROM recommendations r
                JOIN users u ON u.id = r.candidate_id
                LEFT JOIN alumni_profiles ap ON ap.user_id = u.id
                WHERE r.subject_id = CAST(:u AS uuid)
                ORDER BY r.created_at DESC LIMIT 6
                """
            ),
            {"u": user.id},
        ).mappings().all()
        feed["recommendations"] = [
            {**{k: (v.isoformat() if hasattr(v, "isoformat") else v)
                for k, v in dict(r).items()}}
            for r in recs
        ]
        feed["introductions_pending"] = db.execute(
            text("SELECT count(*) FROM introductions "
                 "WHERE requester_id = CAST(:u AS uuid) AND status = 'pending'"),
            {"u": user.id},
        ).scalar()
        feed["networks"] = db.execute(
            text("SELECT count(*) FROM support_networks "
                 "WHERE student_id = CAST(:u AS uuid)"),
            {"u": user.id},
        ).scalar()
        feed["collaborations_active"] = db.execute(
            text(
                """
                SELECT count(*) FROM collaboration_participants cp
                JOIN collaborations c ON c.id = cp.collaboration_id
                WHERE cp.user_id = CAST(:u AS uuid) AND c.status = 'active'
                """
            ),
            {"u": user.id},
        ).scalar()
        goals = db.execute(
            text("SELECT goals, interests, building, support_needs "
                 "FROM student_profiles WHERE user_id = CAST(:u AS uuid)"),
            {"u": user.id},
        ).mappings().first()
        feed["goals"] = dict(goals) if goals else None
    elif user.role == "ALUMNI":
        feed["incoming_requests"] = db.execute(
            text(
                """
                SELECT count(DISTINCT i.id) FROM introductions i
                WHERE i.target_id = CAST(:u AS uuid) AND i.status = 'pending'
                """
            ),
            {"u": user.id},
        ).scalar()
        feed["mentorships_active"] = db.execute(
            text(
                """
                SELECT count(*) FROM collaboration_participants cp
                JOIN collaborations c ON c.id = cp.collaboration_id
                WHERE cp.user_id = CAST(:u AS uuid) AND c.status = 'active'
                """
            ),
            {"u": user.id},
        ).scalar()
        feed["my_opportunities"] = db.execute(
            text("SELECT count(*) FROM opportunities "
                 "WHERE publisher_id = CAST(:u AS uuid) AND is_active = true"),
            {"u": user.id},
        ).scalar()
        feed["contributions"] = db.execute(
            text(
                """
                SELECT count(*) FROM introductions
                WHERE target_id = CAST(:u AS uuid) AND status = 'accepted'
                """
            ),
            {"u": user.id},
        ).scalar()
    return feed
