"""Profile creation & update for students and alumni, including conversational
onboarding (AI extraction with mandatory user review) and CV upload."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, File, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import text

from ..core.auth import CurrentUserDep, DbDep, require_roles
from ..core.config import settings
from ..core.errors import NotFoundError, ValidationAppError
from ..core.audit import audit
from ..services.ai.service import ai_service
from ..services.matching.engine import MatchingEngine

router = APIRouter(prefix="/api/profiles", tags=["profiles"])

VALID_PROVIDE = {
    "mentor_students", "offer_internships", "review_projects",
    "technical_guidance", "career_advice", "support_startups",
    "funding_guidance", "industry_introductions",
}


# --------------------------------------------------------------------------- #
# Schemas
# --------------------------------------------------------------------------- #
class StudentProfileIn(BaseModel):
    program: str = ""
    department: str = ""
    graduation_year: int | None = None
    current_year: int | None = None
    interests: list[str] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    building: list[str] = Field(default_factory=list)
    support_needs: list[str] = Field(default_factory=list)
    visibility: Literal["public", "institution", "private"] = "institution"


class AlumniProfileIn(BaseModel):
    graduation_year: int = Field(ge=1950, le=2100)
    department: str = ""
    current_org: str = ""
    role_title: str = ""
    industry: str = ""
    skills: list[str] = Field(default_factory=list)
    expertise: list[str] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    professional_interests: list[str] = Field(default_factory=list)
    mentorship_preferences: dict[str, Any] = Field(default_factory=dict)
    availability_status: Literal["available", "limited", "unavailable"] = "available"
    available_hours_week: int = Field(default=2, ge=0, le=40)
    available_slots: list[str] = Field(default_factory=list)
    can_provide: list[str] = Field(default_factory=list)
    opportunities_offered: list[str] = Field(default_factory=list)
    opt_out_categories: list[str] = Field(default_factory=list)
    accepts_students: bool = True
    visibility: Literal["public", "institution", "private"] = "institution"


class OnboardingIn(BaseModel):
    role: Literal["student", "alumni"]
    answers: dict[str, str] = Field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Conversational onboarding: extract → user reviews → save
# --------------------------------------------------------------------------- #
@router.post("/onboarding/extract")
def onboarding_extract(payload: OnboardingIn, user: CurrentUserDep, db: DbDep):
    """AI extracts structured fields from free-text answers. The result is a
    PROPOSAL only — nothing is saved until the user posts it back."""
    extracted, mode = ai_service.extract_onboarding_profile(
        db, payload.answers, payload.role,
        user_id=user.id, institution_id=user.institution_id,
    )
    return {"extracted": extracted, "mode": mode,
            "note": "Review and edit before saving — nothing has been stored yet."}


@router.put("/student")
def save_student_profile(payload: StudentProfileIn, user: CurrentUserDep, db: DbDep):
    if user.role not in ("STUDENT", "INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ValidationAppError("Student profile requires a student account")
    db.execute(
        text(
            """
            INSERT INTO student_profiles
              (user_id, institution_id, program, department, graduation_year,
               current_year, interests, goals, building, support_needs, visibility, updated_at)
            VALUES (:u, :i, :prog, :dept, :gy, :cy, :interests, :goals, :building,
                    :needs, :vis, now())
            ON CONFLICT (user_id) DO UPDATE SET
              program = EXCLUDED.program, department = EXCLUDED.department,
              graduation_year = EXCLUDED.graduation_year,
              current_year = EXCLUDED.current_year, interests = EXCLUDED.interests,
              goals = EXCLUDED.goals, building = EXCLUDED.building,
              support_needs = EXCLUDED.support_needs, visibility = EXCLUDED.visibility,
              updated_at = now()
            """
        ),
        {
            "u": user.id,
            "i": user.institution_id,
            "prog": payload.program,
            "dept": payload.department,
            "gy": payload.graduation_year,
            "cy": payload.current_year,
            "interests": json.dumps(payload.interests),
            "goals": json.dumps(payload.goals),
            "building": json.dumps(payload.building),
            "needs": json.dumps(payload.support_needs),
            "vis": payload.visibility,
        },
    )
    _sync_profile_edges(db, user, "student", payload.model_dump())
    _reindex_profile(db, user.id, "student")
    audit(db, actor_id=user.id, action="profile.student.update",
          entity_type="student_profile", entity_id=user.id,
          institution_id=user.institution_id,
          after={"program": payload.program, "goals": payload.goals})
    return {"ok": True}


@router.put("/alumni")
def save_alumni_profile(payload: AlumniProfileIn, user: CurrentUserDep, db: DbDep):
    if user.role not in ("ALUMNI", "INSTITUTION_ADMIN", "SUPER_ADMIN"):
        raise ValidationAppError("Alumni profile requires an alumni account")
    bad = [c for c in payload.can_provide if c not in VALID_PROVIDE]
    if bad:
        raise ValidationAppError(
            f"Unknown capabilities: {', '.join(bad)}",
            details={"valid": sorted(VALID_PROVIDE)},
        )
    db.execute(
        text(
            """
            INSERT INTO alumni_profiles
              (user_id, institution_id, graduation_year, department, current_org,
               role_title, industry, skills, expertise, projects,
               professional_interests, mentorship_preferences, availability_status,
               available_hours_week, available_slots, can_provide,
               opportunities_offered, opt_out_categories, accepts_students,
               visibility, updated_at)
            VALUES (:u, :i, :gy, :dept, :org, :role, :ind, :skills, :expertise,
                    :projects, :interests, :prefs, :avail, :hours, :slots,
                    :provide, :opps, :optout, :accepts, :vis, now())
            ON CONFLICT (user_id) DO UPDATE SET
              graduation_year = EXCLUDED.graduation_year, department = EXCLUDED.department,
              current_org = EXCLUDED.current_org, role_title = EXCLUDED.role_title,
              industry = EXCLUDED.industry, skills = EXCLUDED.skills,
              expertise = EXCLUDED.expertise, projects = EXCLUDED.projects,
              professional_interests = EXCLUDED.professional_interests,
              mentorship_preferences = EXCLUDED.mentorship_preferences,
              availability_status = EXCLUDED.availability_status,
              available_hours_week = EXCLUDED.available_hours_week,
              available_slots = EXCLUDED.available_slots,
              can_provide = EXCLUDED.can_provide,
              opportunities_offered = EXCLUDED.opportunities_offered,
              opt_out_categories = EXCLUDED.opt_out_categories,
              accepts_students = EXCLUDED.accepts_students,
              visibility = EXCLUDED.visibility, updated_at = now()
            """
        ),
        {
            "u": user.id,
            "i": user.institution_id,
            "gy": payload.graduation_year,
            "dept": payload.department,
            "org": payload.current_org,
            "role": payload.role_title,
            "ind": payload.industry,
            "skills": json.dumps(payload.skills),
            "expertise": json.dumps(payload.expertise),
            "projects": json.dumps(payload.projects),
            "interests": json.dumps(payload.professional_interests),
            "prefs": json.dumps(payload.mentorship_preferences),
            "avail": payload.availability_status,
            "hours": payload.available_hours_week,
            "slots": json.dumps(payload.available_slots),
            "provide": json.dumps(payload.can_provide),
            "opps": json.dumps(payload.opportunities_offered),
            "optout": json.dumps([o.lower() for o in payload.opt_out_categories]),
            "accepts": payload.accepts_students,
            "vis": payload.visibility,
        },
    )
    _sync_profile_edges(db, user, "alumni", payload.model_dump())
    _reindex_profile(db, user.id, "alumni")
    audit(db, actor_id=user.id, action="profile.alumni.update",
          entity_type="alumni_profile", entity_id=user.id,
          institution_id=user.institution_id,
          after={"org": payload.current_org, "can_provide": payload.can_provide})
    return {"ok": True}


@router.get("/me")
def my_profile(user: CurrentUserDep, db: DbDep):
    if user.role == "ALUMNI":
        row = db.execute(
            text("SELECT * FROM alumni_profiles WHERE user_id = :u"), {"u": user.id}
        ).mappings().first()
    elif user.role == "STUDENT":
        row = db.execute(
            text("SELECT * FROM student_profiles WHERE user_id = :u"), {"u": user.id}
        ).mappings().first()
    else:
        row = None
    return dict(row) if row else None


@router.get("/{user_id}")
def public_profile(user_id: str, viewer: CurrentUserDep, db: DbDep):
    """Visibility-enforced profile read."""
    u = db.execute(
        text("SELECT id, role, institution_id, full_name, bio, avatar_url, visibility, status "
             "FROM users WHERE id = :i"),
        {"i": user_id},
    ).mappings().first()
    if not u:
        raise NotFoundError("User not found")
    if u["status"] != "active":
        raise NotFoundError("User not found")
    # tenant + visibility rules
    if viewer.role != "SUPER_ADMIN" \
            and str(u["institution_id"]) != str(viewer.institution_id):
        raise NotFoundError("User not found")  # no cross-tenant enumeration
    # effective visibility: users-level flag OR the profile's own setting
    _pv_row = None
    if u["role"] == "STUDENT":
        _pv_row = db.execute(
            text("SELECT visibility FROM student_profiles WHERE user_id = :i"),
            {"i": user_id},
        ).mappings().first()
    elif u["role"] == "ALUMNI":
        _pv_row = db.execute(
            text("SELECT visibility FROM alumni_profiles WHERE user_id = :i"),
            {"i": user_id},
        ).mappings().first()
    effective_vis = _pv_row["visibility"] if _pv_row else u["visibility"]
    if "private" in (u["visibility"], effective_vis) and viewer.id != user_id:
        raise NotFoundError("This profile is private")
    if u["visibility"] == "institution" and viewer.role == "ALUMNI" \
            and viewer.id != user_id and u["role"] == "STUDENT":
        # alumni may view student profiles only when visibility allows institution-wide
        pass  # institution visibility allows it within tenant
    out = {
        "id": str(u["id"]), "full_name": u["full_name"], "role": u["role"],
        "bio": u["bio"], "avatar_url": u["avatar_url"], "visibility": u["visibility"],
    }
    if u["role"] == "STUDENT":
        p = db.execute(
            text("SELECT * FROM student_profiles WHERE user_id = :u"), {"i": user_id, "u": user_id}
        ).mappings().first()
        out["student_profile"] = dict(p) if p else None
    elif u["role"] == "ALUMNI":
        p = db.execute(
            text("SELECT * FROM alumni_profiles WHERE user_id = :u"), {"u": user_id}
        ).mappings().first()
        out["alumni_profile"] = dict(p) if p else None
        # contact info shared only post-acceptance (checked by caller via intros)
        out["contact_shared"] = _contact_shared(db, viewer.id, user_id)
        if not out["contact_shared"]:
            if p:
                out["alumni_profile"].pop("cv_path", None)
    return out


def _contact_shared(db, viewer_id: str, target_id: str) -> bool:
    row = db.execute(
        text(
            """
            SELECT 1 FROM introductions
            WHERE status = 'accepted'
              AND ((requester_id = :v AND target_id = :t)
                OR (requester_id = :t AND target_id = :v))
            LIMIT 1
            """
        ),
        {"v": viewer_id, "t": target_id},
    ).first()
    return bool(row)


# --------------------------------------------------------------------------- #
# CV upload + AI-assisted extraction (alumni)
# --------------------------------------------------------------------------- #
@router.post("/alumni/cv")
async def upload_cv(file: UploadFile = File(...), user: CurrentUserDep = None, db: DbDep = None):
    if user.role != "ALUMNI":
        raise ValidationAppError("CV upload is for alumni accounts")
    if not file.filename or not file.filename.lower().endswith((".pdf", ".txt", ".docx")):
        raise ValidationAppError("Only .pdf, .txt or .docx files are accepted")
    content = await file.read()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise ValidationAppError(f"File exceeds {settings.max_upload_mb}MB limit")
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    safe_name = re.sub(r"[^a-zA-Z0-9._-]", "_", file.filename)[:80]
    dest = upload_dir / f"{user.id}_{safe_name}"
    dest.write_bytes(content)

    db.execute(
        text("UPDATE alumni_profiles SET cv_path = :p, updated_at = now() WHERE user_id = :u"),
        {"p": str(dest), "u": user.id},
    )

    # Extract text for AI review (pdf: best-effort; txt/docx raw)
    text_content = _extract_text(dest, safe_name.lower())
    proposal, mode = (None, ai_service.mode(db))
    if text_content:
        try:
            proposal, mode = ai_service.extract_alumni_capabilities(
                db, text_content[:8000], user_id=user.id,
                institution_id=user.institution_id,
            )
            proposal = proposal.model_dump()
        except Exception as exc:  # provider error surfaced, CV still saved
            return {"saved": True, "proposal": None, "mode": mode,
                    "warning": f"CV saved but AI extraction failed: {exc}"}
    return {"saved": True, "proposal": proposal, "mode": mode,
            "note": "Approve or edit the extracted fields, then save via PUT /api/profiles/alumni"}


def _extract_text(path: Path, lower_name: str) -> str:
    try:
        if lower_name.endswith(".txt"):
            return path.read_text(errors="ignore")[:20000]
        if lower_name.endswith(".pdf"):
            try:
                import pypdf  # optional
                reader = pypdf.PdfReader(str(path))
                return "\n".join((p.extract_text() or "") for p in reader.pages)[:20000]
            except Exception:
                return ""
        if lower_name.endswith(".docx"):
            import zipfile
            from xml.etree import ElementTree as ET

            with zipfile.ZipFile(path) as z:
                xml = z.read("word/document.xml")
            root = ET.fromstring(xml)
            return " ".join(t.text or "" for t in root.iter() if t.tag.endswith("}t"))[:20000]
    except Exception:
        return ""
    return ""


# --------------------------------------------------------------------------- #
# Graph edge + embedding sync helpers (used by profiles/opportunities)
# --------------------------------------------------------------------------- #
def _sync_profile_edges(db, user, kind: str, data: dict) -> None:
    """Keep HAS_SKILL / CAN_PROVIDE / INTERESTED_IN edges consistent with profile."""
    inst = user.institution_id
    if not inst:
        return
    etype = "ALUMNI" if kind == "alumni" else "STUDENT"
    # remove previous system-managed skill edges
    db.execute(
        text(
            """
            DELETE FROM graph_edges
            WHERE institution_id = :i AND src_type = :t AND src_id = CAST(:u AS uuid)
              AND rel_type IN ('HAS_SKILL','CAN_PROVIDE','INTERESTED_IN','HAS_EXPERTISE')
              AND source = 'system'
            """
        ),
        {"i": inst, "t": etype, "u": user.id},
    )

    def ensure_skill_edge(skill_name: str, rel: str) -> None:
        slug = re.sub(r"[^a-z0-9]+", "-", skill_name.lower()).strip("-")
        if not slug:
            return
        srow = db.execute(
            text("INSERT INTO skills (name, slug) VALUES (:n, :s) "
                 "ON CONFLICT (slug) DO UPDATE SET name = EXCLUDED.name "
                 "RETURNING id"),
            {"n": skill_name.strip()[:60], "s": slug},
        ).first()
        db.execute(
            text(
                """
                INSERT INTO graph_edges
                  (institution_id, src_type, src_id, rel_type, dst_type, dst_id,
                   source, verification_status, created_by)
                VALUES (:i, :t, CAST(:u AS uuid), :rel, 'SKILL', :s, 'system',
                        'unverified', CAST(:u AS uuid))
                ON CONFLICT DO NOTHING
                """
            ),
            {"i": inst, "t": etype, "u": user.id, "rel": rel, "s": str(srow.id)},
        )

    if kind == "alumni":
        for s in (data.get("skills") or [])[:20]:
            name = s["name"] if isinstance(s, dict) else str(s)
            ensure_skill_edge(name, "HAS_EXPERTISE")
        for c in (data.get("can_provide") or [])[:10]:
            db.execute(
                text(
                    """
                    INSERT INTO graph_edges
                      (institution_id, src_type, src_id, rel_type, dst_type, dst_id,
                       metadata, source, verification_status, created_by)
                    VALUES (:i, :t, CAST(:u AS uuid), 'CAN_PROVIDE', 'NEED',
                            gen_random_uuid(), :meta, 'system', 'verified',
                            CAST(:u AS uuid))
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"i": inst, "t": etype, "u": user.id,
                 "meta": json.dumps({"capability": str(c)})},
            )
        for d in (data.get("professional_interests") or data.get("opt_out_categories") or [])[:10]:
            db.execute(
                text(
                    """
                    INSERT INTO graph_edges
                      (institution_id, src_type, src_id, rel_type, dst_type, dst_id,
                       metadata, source, verification_status, created_by)
                    VALUES (:i, :t, CAST(:u AS uuid), 'INTERESTED_IN', 'INDUSTRY',
                            gen_random_uuid(), :meta, 'system', 'unverified',
                            CAST(:u AS uuid))
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"i": inst, "t": etype, "u": user.id, "meta": json.dumps({"name": str(d)})},
            )
    else:
        for s in (data.get("interests") or [])[:15]:
            ensure_skill_edge(str(s), "HAS_SKILL")
        for g in (data.get("goals") or [])[:10]:
            db.execute(
                text(
                    """
                    INSERT INTO graph_edges
                      (institution_id, src_type, src_id, rel_type, dst_type, dst_id,
                       metadata, source, verification_status, created_by)
                    VALUES (:i, 'STUDENT', CAST(:u AS uuid), 'NEEDS', 'GOAL',
                            gen_random_uuid(), :meta, 'system', 'unverified',
                            CAST(:u AS uuid))
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"i": inst, "u": user.id, "meta": json.dumps({"goal": str(g)})},
            )


def _reindex_profile(db, user_id: str, kind: str) -> None:
    """Refresh the profile embedding with the active embedding provider."""
    if kind == "alumni":
        row = db.execute(
            text("SELECT skills, expertise, professional_interests, role_title, "
                 "current_org, industry, can_provide FROM alumni_profiles "
                 "WHERE user_id = :u"),
            {"u": user_id},
        ).mappings().first()
        if not row:
            return
        blob = " ".join(
            [str(row["role_title"] or ""), str(row["current_org"] or ""),
             str(row["industry"] or "")]
            + [x if isinstance(x, str) else x.get("name", "")
               for x in (row["skills"] or [])]
            + [x if isinstance(x, str) else str(x)
               for x in (row["expertise"] or []) + (row["professional_interests"] or [])
                              + (row["can_provide"] or [])]
        )
        table = "alumni_profiles"
    else:
        row = db.execute(
            text("SELECT program, department, interests, goals, building, support_needs "
                 "FROM student_profiles WHERE user_id = :u"),
            {"u": user_id},
        ).mappings().first()
        if not row:
            return
        blob = " ".join(
            [str(row["program"] or ""), str(row["department"] or "")]
            + [str(x) for x in (row["interests"] or []) + (row["goals"] or [])
               + (row["building"] or []) + (row["support_needs"] or [])]
        )
        table = "student_profiles"
    if not blob.strip():
        return
    try:
        vec = ai_service.embed(db, [blob])[0]
    except Exception:
        return  # provider failure already recorded in usage; profile stays usable
    from sqlalchemy import cast, literal  # noqa: F401
    db.execute(
        text(
            f"UPDATE {table} SET embedding = CAST(:v AS vector), "
            "embedding_updated_at = now() WHERE user_id = :u"
        ),
        {"v": json.dumps(vec), "u": user_id},
    )
