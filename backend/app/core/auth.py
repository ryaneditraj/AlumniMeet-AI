"""Authentication dependencies and role-based authorization (backend-enforced)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Generator

import jwt as pyjwt
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..core.errors import ForbiddenError, UnauthorizedError
from ..core.security import decode_token

# Role hierarchy helpers
ROLES = {"SUPER_ADMIN", "INSTITUTION_ADMIN", "STUDENT", "ALUMNI"}


@dataclass
class CurrentUser:
    id: str
    role: str
    institution_id: str | None
    email: str = ""
    full_name: str = ""
    status: str = "active"


def _extract_token(authorization: str | None) -> str:
    if not authorization:
        raise UnauthorizedError("Missing Authorization header")
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise UnauthorizedError("Authorization header must be 'Bearer <token>'")
    return token


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    db: Annotated[Session, Depends(get_db)] = None,
) -> CurrentUser:
    token = _extract_token(authorization)
    try:
        payload = decode_token(token)
    except pyjwt.PyJWTError:
        raise UnauthorizedError("Invalid or expired token")
    if payload.get("type") != "access":
        raise UnauthorizedError("Access token required")

    # Load fresh user state (role/status changes take effect immediately)
    from sqlalchemy import text as sa_text

    row = db.execute(
        sa_text(
            "SELECT id, role, institution_id, email, full_name, status FROM users WHERE id = :id"
        ),
        {"id": payload["sub"]},
    ).first()
    if not row:
        raise UnauthorizedError("User no longer exists")
    if row.status != "active":
        raise ForbiddenError("Account is not active")
    return CurrentUser(
        id=str(row.id),
        role=row.role,
        institution_id=str(row.institution_id) if row.institution_id else None,
        email=row.email,
        full_name=row.full_name,
        status=row.status,
    )


def require_roles(*roles: str):
    def dependency(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
        if user.role not in roles:
            raise ForbiddenError(f"Requires one of: {', '.join(roles)}")
        return user

    return dependency


def require_institution_access(user: CurrentUser, institution_id: str) -> None:
    """Tenant isolation: admins/students may only touch their own institution."""
    if user.role == "SUPER_ADMIN":
        return
    if user.institution_id != institution_id:
        raise ForbiddenError("Cross-institution access denied")


def require_admin(user: CurrentUser) -> CurrentUser:
    if user.role not in ("SUPER_ADMIN", "INSTITUTION_ADMIN"):
        raise ForbiddenError("Administrator access required")
    return user


def require_super_admin(user: CurrentUser) -> CurrentUser:
    if user.role != "SUPER_ADMIN":
        raise ForbiddenError("Super admin access required")
    return user


# Convenient aliases for routers
CurrentUserDep = Annotated[CurrentUser, Depends(get_current_user)]
DbDep = Annotated[Session, Depends(get_db)]
