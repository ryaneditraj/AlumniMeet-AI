"""Authentication: register, login, refresh, me. Self-hosted JWT auth
(functional alternative to Supabase Auth — see README for swap-in notes)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..core.auth import CurrentUser, CurrentUserDep, DbDep, require_roles
from ..core.config import settings
from ..core.errors import ConflictError, UnauthorizedError, ValidationAppError
from ..core.rate_limit import check_rate_limit
from ..core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    role: str = Field(pattern="^(STUDENT|ALUMNI|INSTITUTION_ADMIN)$")
    institution_slug: str | None = None
    institution_name: str | None = None  # used only when creating a new institution


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: dict


def _public_user(row) -> dict:
    return {
        "id": str(row.id),
        "email": row.email,
        "full_name": row.full_name,
        "role": row.role,
        "institution_id": str(row.institution_id) if row.institution_id else None,
        "status": row.status,
        "visibility": row.visibility,
        "avatar_url": row.avatar_url,
        "bio": row.bio,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "last_login_at": row.last_login_at.isoformat() if row.last_login_at else None,
    }


@router.post("/register", response_model=TokenOut, status_code=201)
def register(payload: RegisterIn, request: Request, db: DbDep):
    if not settings.allow_registration:
        raise ValidationAppError("Registration is currently disabled")
    check_rate_limit("auth", request.client.host if request.client else "?",
                     settings.auth_rate_limit_per_minute)

    existing = db.execute(
        text("SELECT 1 FROM users WHERE lower(email) = lower(:e)"),
        {"e": payload.email},
    ).first()
    if existing:
        raise ConflictError("An account with this email already exists")

    # Institution resolution. A slug joins an existing campus. A name creates
    # one (or reuses the same slug) so the first student, alumni, or admin
    # can stand up a campus. With neither, students and alumni join the
    # oldest active campus.
    institution_id = None
    if payload.institution_slug:
        inst = db.execute(
            text("SELECT id FROM institutions WHERE slug = :s AND status='active'"),
            {"s": payload.institution_slug},
        ).first()
        if not inst:
            raise ValidationAppError(f"Unknown institution '{payload.institution_slug}'")
        institution_id = str(inst.id)
    elif payload.institution_name:
        slug = _slugify(payload.institution_name)
        inst = db.execute(
            text("SELECT id FROM institutions WHERE slug = :s"),
            {"s": slug},
        ).first()
        if inst:
            institution_id = str(inst.id)
        else:
            row = db.execute(
                text(
                    "INSERT INTO institutions (name, slug) VALUES (:n, :s) "
                    "RETURNING id"
                ),
                {"n": payload.institution_name, "s": slug},
            ).first()
            institution_id = str(row.id)
            db.execute(
                text("INSERT INTO departments (institution_id, name) VALUES (:i, 'General')"),
                {"i": institution_id},
            )
    elif payload.role in ("STUDENT", "ALUMNI"):
        inst = db.execute(
            text("SELECT id FROM institutions WHERE status='active' ORDER BY created_at LIMIT 1")
        ).first()
        if not inst:
            raise ValidationAppError("No institution available — ask an administrator")
        institution_id = str(inst.id)
    elif payload.role == "INSTITUTION_ADMIN":
        raise ValidationAppError("institution_slug or institution_name required")

    row = db.execute(
        text(
            """
            INSERT INTO users (institution_id, email, password_hash, full_name, role)
            VALUES (:inst, :email, :pw, :name, :role)
            RETURNING *
            """
        ),
        {
            "inst": institution_id,
            "email": payload.email.lower(),
            "pw": hash_password(payload.password),
            "name": payload.full_name.strip(),
            "role": payload.role,
        },
    ).first()
    db.flush()

    # Create empty profile shells so dashboards render immediately
    if payload.role == "STUDENT" and institution_id:
        db.execute(
            text(
                "INSERT INTO student_profiles (user_id, institution_id) "
                "VALUES (:u, :i) ON CONFLICT DO NOTHING"
            ),
            {"u": str(row.id), "i": institution_id},
        )
    elif payload.role == "ALUMNI" and institution_id:
        db.execute(
            text(
                "INSERT INTO alumni_profiles (user_id, institution_id, graduation_year) "
                "VALUES (:u, :i, 2020) ON CONFLICT DO NOTHING"
            ),
            {"u": str(row.id), "i": institution_id},
        )
    db.flush()
    return _issue_tokens(db, row)


@router.post("/login", response_model=TokenOut)
def login(payload: LoginIn, request: Request, db: DbDep):
    check_rate_limit("auth", request.client.host if request.client else "?",
                     settings.auth_rate_limit_per_minute)
    row = db.execute(
        text("SELECT * FROM users WHERE lower(email) = lower(:e)"),
        {"e": payload.email},
    ).first()
    if not row or not verify_password(payload.password, row.password_hash):
        raise UnauthorizedError("Invalid email or password")
    if row.status != "active":
        raise UnauthorizedError("Account is not active — contact your administrator")
    db.execute(
        text("UPDATE users SET last_login_at = now() WHERE id = :i"), {"i": str(row.id)}
    )
    return _issue_tokens(db, row)


@router.post("/refresh", response_model=TokenOut)
def refresh(payload: RefreshIn, db: DbDep):
    try:
        data = decode_token(payload.refresh_token)
    except Exception:
        raise UnauthorizedError("Invalid refresh token")
    if data.get("type") != "refresh":
        raise UnauthorizedError("Invalid refresh token")
    jti = data.get("jti")
    stored = db.execute(
        text(
            "SELECT id FROM refresh_tokens WHERE jti = :j AND revoked = false "
            "AND expires_at > now()"
        ),
        {"j": jti},
    ).first()
    if not stored:
        raise UnauthorizedError("Refresh token revoked or expired")
    # rotate
    db.execute(text("UPDATE refresh_tokens SET revoked = true WHERE id = :i"),
               {"i": str(stored.id)})
    row = db.execute(text("SELECT * FROM users WHERE id = :i"), {"i": data["sub"]}).first()
    if not row or row.status != "active":
        raise UnauthorizedError("Account unavailable")
    return _issue_tokens(db, row)


@router.get("/me")
def me(user: CurrentUserDep, db: DbDep):
    row = db.execute(
        text(
            """
            SELECT u.*, i.name AS institution_name, i.slug AS institution_slug
            FROM users u LEFT JOIN institutions i ON i.id = u.institution_id
            WHERE u.id = :i
            """
        ),
        {"i": user.id},
    ).first()
    if not row:
        raise UnauthorizedError()
    out = _public_user(row)
    out["institution_name"] = row.institution_name
    out["institution_slug"] = row.institution_slug
    # profile completeness hints
    if user.role == "STUDENT":
        p = db.execute(
            text("SELECT program, interests, goals, onboarding_answers FROM student_profiles "
                 "WHERE user_id = :i"),
            {"i": user.id},
        ).mappings().first()
        out["profile"] = dict(p) if p else None
        out["profile_complete"] = bool(p and p.program and (p.goals or p.interests))
    elif user.role == "ALUMNI":
        p = db.execute(
            text("SELECT graduation_year, department, current_org, role_title, skills, "
                 "can_provide, availability_status FROM alumni_profiles WHERE user_id = :i"),
            {"i": user.id},
        ).mappings().first()
        out["profile"] = {k: v for k, v in dict(p).items()} if p else None
        out["profile_complete"] = bool(p and p.current_org and p.skills)
    return out


@router.post("/logout")
def logout(payload: RefreshIn, db: DbDep):
    try:
        data = decode_token(payload.refresh_token)
        if data.get("jti"):
            db.execute(
                text("UPDATE refresh_tokens SET revoked = true WHERE jti = :j"),
                {"j": data["jti"]},
            )
    except Exception:
        pass
    return {"ok": True}


# --------------------------------------------------------------------------- #
def _issue_tokens(db: Session, row) -> TokenOut:
    access = create_access_token(str(row.id), row.role,
                                 str(row.institution_id) if row.institution_id else None)
    refresh_tok = create_refresh_token(str(row.id))
    import jwt as pyjwt

    data = decode_token(refresh_tok)
    db.execute(
        text(
            "INSERT INTO refresh_tokens (user_id, jti, expires_at) "
            "VALUES (:u, :j, to_timestamp(:e))"
        ),
        {"u": str(row.id), "j": data["jti"], "e": data["exp"]},
    )
    db.flush()
    return TokenOut(
        access_token=access,
        refresh_token=refresh_tok,
        user=_public_user(row),
    )


def _slugify(name: str) -> str:
    import re

    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "institution"
