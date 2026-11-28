"""Test fixtures: isolated test database (separate pgserver data dir), a
FastAPI TestClient with migrations applied, and role helpers.

Env must be configured BEFORE any app import (settings are cached at import).
"""
from __future__ import annotations

import os
import sys
import uuid
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]

# Isolated test DB (never touches the dev database under backend/data/pg)
os.environ["PG_DATA_DIR"] = str(BACKEND_ROOT / "data" / "pg-test")
os.environ["DATABASE_URL"] = ""
os.environ["ENVIRONMENT"] = "test"
# TestClient comes from a single IP — raise auth rate limits so suites don't 429
os.environ["AUTH_RATE_LIMIT_PER_MINUTE"] = "10000"
os.environ["AI_RATE_LIMIT_PER_MINUTE"] = "10000"
os.environ["JWT_SECRET"] = "test-only-secret"
os.environ["SECRETS_KEY"] = "test-only-secrets-key-0123456789abcdef"

sys.path.insert(0, str(BACKEND_ROOT))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402


@pytest.fixture(scope="session")
def client():
    from app.main import create_app

    app = create_app()
    with TestClient(app) as c:  # runs lifespan → pgvector + migrations
        yield c


@pytest.fixture(scope="session")
def super_admin(client):
    """Super admin created directly (register endpoint cannot grant the role)."""
    from app.core.database import session_scope
    from app.core.security import hash_password
    from sqlalchemy import text

    email = "root@example.com"
    with session_scope() as db:
        exists = db.execute(
            text("SELECT 1 FROM users WHERE lower(email) = lower(:e)"), {"e": email}
        ).first()
        if not exists:
            db.execute(
                text(
                    "INSERT INTO users (email, password_hash, full_name, role) "
                    "VALUES (:e, :h, 'Test Root', 'SUPER_ADMIN')"
                ),
                {"e": email, "h": hash_password("RootPass123!")},
            )
    return _login(client, email, "RootPass123!")


def _login(client: TestClient, email: str, password: str) -> dict:
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    data = r.json()
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "refresh_token": data["refresh_token"],
        "user": data["user"],
        "email": email,
        "password": password,
    }


def auth(headers: dict) -> dict:
    return {"Authorization": headers["Authorization"]}


def register(
    client: TestClient,
    role: str,
    *,
    institution_slug: str | None = None,
    institution_name: str | None = None,
    name: str | None = None,
) -> dict:
    """Register a user and return their auth context."""
    tag = uuid.uuid4().hex[:8]
    email = f"{role.lower()}-{tag}@example.com"
    payload = {
        "email": email,
        "password": "TestPass123!",
        "full_name": name or f"Test {role} {tag}",
        "role": role,
    }
    if institution_slug:
        payload["institution_slug"] = institution_slug
    if institution_name:
        payload["institution_name"] = institution_name
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 201, r.text
    data = r.json()
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "refresh_token": data["refresh_token"],
        "user": data["user"],
        "email": email,
        "password": "TestPass123!",
    }


@pytest.fixture(scope="session")
def institution(client):
    """A fresh institution: registering its admin creates the institution too."""
    import re

    name = f"Test University {uuid.uuid4().hex[:6]}"
    admin = register(client, "INSTITUTION_ADMIN", institution_name=name)
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return {
        "slug": slug,
        "name": name,
        "admin": admin,
        "id": admin["user"]["institution_id"],
    }


@pytest.fixture(autouse=True)
def _no_active_provider():
    """Never let an activated provider leak into other tests (no silent mode
    changes across tests): force local mode after every test."""
    yield
    from sqlalchemy import text as sa_text

    from app.core.database import session_scope
    from app.services.ai.registry import registry

    with session_scope() as db:
        db.execute(
            sa_text(
                "UPDATE ai_providers SET is_chat_default = false, "
                "is_embeddings_default = false "
                "WHERE is_chat_default OR is_embeddings_default"
            )
        )
    registry.invalidate()


@pytest.fixture()
def student(client, institution):
    return register(client, "STUDENT", institution_slug=institution["slug"])


@pytest.fixture()
def alumni(client, institution):
    return register(client, "ALUMNI", institution_slug=institution["slug"])


_profile_defaults = {
    "program": "B.Tech Computer Science",
    "department": "CSE",
    "graduation_year": 2027,
    "current_year": 3,
    "interests": ["Robotics"],
    "goals": ["Build products"],
    "building": ["Drone prototypes"],
    "support_needs": ["Mentorship"],
    "visibility": "institution",
}


def save_student_profile(client: TestClient, headers: dict, **overrides) -> dict:
    payload = {**_profile_defaults, **overrides}
    r = client.put("/api/profiles/student", json=payload,
                   headers={"Authorization": headers["Authorization"]})
    assert r.status_code == 200, r.text
    return payload


_alumni_defaults = {
    "graduation_year": 2018,
    "department": "CSE",
    "current_org": "Acme Labs",
    "role_title": "Engineer",
    "industry": "Technology",
    "skills": ["Python"],
    "expertise": ["Software"],
    "projects": [],
    "professional_interests": ["Mentoring"],
    "mentorship_preferences": {},
    "availability_status": "available",
    "available_hours_week": 4,
    "available_slots": ["weekends"],
    "can_provide": ["mentor_students"],
    "opportunities_offered": [],
    "opt_out_categories": [],
    "accepts_students": True,
    "visibility": "institution",
}


def save_alumni_profile(client: TestClient, headers: dict, **overrides) -> dict:
    payload = {**_alumni_defaults, **overrides}
    r = client.put("/api/profiles/alumni", json=payload,
                   headers={"Authorization": headers["Authorization"]})
    assert r.status_code == 200, r.text
    return payload
