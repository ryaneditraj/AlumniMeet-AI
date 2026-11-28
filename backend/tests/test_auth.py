"""Auth: registration, login, refresh, /me, disabled accounts."""
from __future__ import annotations

from .conftest import auth, register


def _err(r) -> dict:
    body = r.json()
    assert "error" in body, body
    return body["error"]


def test_register_and_me(client):
    ctx = register(client, "STUDENT", institution_name="Auth University One")
    r = client.get("/api/auth/me", headers=auth(ctx))
    assert r.status_code == 200
    me = r.json()
    assert me["email"] == ctx["email"]
    assert me["role"] == "STUDENT"
    assert me["institution_id"]  # institution auto-created + linked
    assert me["status"] == "active"


def test_register_duplicate_email(client):
    import uuid
    payload = {
        "email": f"dup-{uuid.uuid4().hex[:8]}@example.com",
        "password": "TestPass123!",
        "full_name": "Dup User", "role": "STUDENT",
        "institution_name": "Auth University Dup",
    }
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/register", json=payload)
    assert r.status_code == 409
    assert _err(r)["code"] == "conflict"


def test_register_validation(client):
    r = client.post("/api/auth/register", json={
        "email": "x@example.com", "password": "short", "full_name": "X",
        "role": "STUDENT",
    })
    assert r.status_code == 422
    r = client.post("/api/auth/register", json={
        "email": "x@example.com", "password": "TestPass123!", "full_name": "X",
        "role": "ROBOT",
    })
    assert r.status_code == 422


def test_login_wrong_password(client):
    ctx = register(client, "STUDENT", institution_name="Auth University Login")
    r = client.post("/api/auth/login", json={"email": ctx["email"],
                                             "password": "WrongPass99!"})
    assert r.status_code == 401
    assert _err(r)["code"] == "unauthorized"


def test_login_and_me_require_token(client):
    register(client, "STUDENT", institution_name="Auth University Token")
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    r = client.post("/api/auth/login", json={"email": "ghost@example.com",
                                             "password": "Whatever123"})
    assert r.status_code == 401


def test_refresh_rotates_tokens(client):
    ctx = register(client, "STUDENT", institution_name="Auth University Refresh")
    r = client.post("/api/auth/refresh", json={"refresh_token": ctx["refresh_token"]})
    assert r.status_code == 200
    data = r.json()
    assert data["access_token"] and data["refresh_token"]
    # new access token works
    r = client.get("/api/auth/me", headers={"Authorization":
                                            f"Bearer {data['access_token']}"})
    assert r.status_code == 200
    # garbage refresh rejected
    r = client.post("/api/auth/refresh", json={"refresh_token": "not-a-token"})
    assert r.status_code == 401


def test_disabled_user_blocked_everywhere(client, institution):
    """Disabled account: login fails, existing access token rejected (403)."""
    ctx = register(client, "STUDENT", institution_slug=institution["slug"])
    uid = ctx["user"]["id"]
    admin = institution["admin"]
    # admin disables the account
    r = client.patch(f"/api/admin/users/{uid}", json={"status": "disabled"},
                     headers=auth(admin))
    assert r.status_code == 200, r.text
    # login rejected
    r = client.post("/api/auth/login", json={"email": ctx["email"],
                                             "password": ctx["password"]})
    assert r.status_code == 401
    # previously-issued access token now rejected with 403
    r = client.get("/api/auth/me", headers=auth(ctx))
    assert r.status_code == 403
    assert _err(r)["code"] == "forbidden"


def test_unauthenticated_admin_rejected(client):
    r = client.get("/api/admin/overview")
    assert r.status_code == 401
