"""AI provider: key masking/encryption, activate/deactivate switching, no
silent fallback (unreachable activated provider → 502), usage RBAC."""
from __future__ import annotations

from .conftest import auth

RAW_KEY = "sk-test-abcdef123456"


def _err(r) -> dict:
    body = r.json()
    assert "error" in body, body
    return body["error"]


def _create(client, super_admin, **over):
    payload = {
        "name": "Mask Test Provider",
        "base_url": "http://127.0.0.1:9/v1",  # unreachable (discard port)
        "api_key": RAW_KEY,
        "model_name": "test-model",
        "purpose": "chat",
        "timeout_seconds": 5,
        "max_retries": 0,  # no backoff sleeps in tests
    }
    payload.update(over)
    r = client.post("/api/ai/providers", headers=auth(super_admin), json=payload)
    assert r.status_code == 201, r.text
    return r.json()["provider"]


def test_key_masked_and_never_returned(client, super_admin):
    prov = _create(client, super_admin)
    # masked to last 4 chars, raw key absent from response body
    assert prov["api_key_masked"] == "••••••••3456"
    assert prov["has_api_key"] is True
    assert "api_key" not in prov
    # list endpoint also masked
    r = client.get("/api/ai/providers", headers=auth(super_admin))
    body = r.text
    assert RAW_KEY not in body
    listed = r.json()["providers"]
    assert listed[0]["api_key_masked"] == "••••••••3456"
    # status endpoint never leaks keys
    r = client.get("/api/ai/status", headers=auth(super_admin))
    assert RAW_KEY not in r.text


def test_key_encrypted_at_rest(client, super_admin):
    from sqlalchemy import text as sa_text
    from app.core.database import session_scope
    from app.core.security import decrypt_secret

    prov = _create(client, super_admin, name="At Rest Provider")
    with session_scope() as db:
        row = db.execute(sa_text(
            "SELECT api_key_encrypted FROM ai_providers WHERE id = CAST(:i AS uuid)"
        ), {"i": prov["id"]}).first()
    assert row is not None and row[0]
    assert RAW_KEY not in row[0]          # not stored in plaintext
    assert decrypt_secret(row[0]) == RAW_KEY  # but recoverable (round-trip)


def test_key_rotation_update(client, super_admin):
    prov = _create(client, super_admin, name="Rotate Provider")
    r = client.patch(f"/api/ai/providers/{prov['id']}", headers=auth(super_admin),
                     json={"api_key": "sk-rotated-zzzz9999"})
    assert r.status_code == 200, r.text
    assert r.json()["provider"]["api_key_masked"] == "••••••••9999"
    assert "sk-rotated" not in r.text


def test_provider_switching_without_code_changes(client, super_admin, student):
    """create → status local → activate → status llm → AI call surfaces
    provider_error (no silent fallback) → deactivate → local again."""
    prov = _create(client, super_admin, name="Switch Provider")

    # not yet activated → local mode
    r = client.get("/api/ai/status", headers=auth(student))
    assert r.json()["mode"] == "local"

    # test endpoint reports unreachable cleanly (no crash, no fake success)
    r = client.post(f"/api/ai/providers/{prov['id']}/test", headers=auth(super_admin))
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert "error" in r.json()

    # activate → mode llm (no code change, admin-driven)
    r = client.post(f"/api/ai/providers/{prov['id']}/activate",
                    headers=auth(super_admin), json={})
    assert r.status_code == 200, r.text
    r = client.get("/api/ai/status", headers=auth(student))
    st = r.json()
    assert st["mode"] == "llm"
    assert st["chat"]["provider"] == "Switch Provider"
    assert st["chat"]["model"] == "test-model"

    # AI call with unreachable provider → 502 provider_error, NOT local fallback
    r = client.post("/api/matching/interpret", headers=auth(student),
                    json={"text": "I need mentorship for my startup",
                          "direction": "student_to_alumni"})
    assert r.status_code == 502, r.text
    assert _err(r)["code"] == "provider_error"

    # run also surfaces the error (intent extraction path)
    r = client.post("/api/matching/run", headers=auth(student),
                    json={"text": "I need mentorship", "save_request": False})
    assert r.status_code == 502
    assert _err(r)["code"] == "provider_error"

    # deactivate → back to local without any code change
    r = client.post(f"/api/ai/providers/{prov['id']}/deactivate",
                    headers=auth(super_admin), json={})
    assert r.status_code == 200, r.text
    assert client.get("/api/ai/status", headers=auth(student)).json()["mode"] == "local"
    r = client.post("/api/matching/interpret", headers=auth(student),
                    json={"text": "I need mentorship for my startup",
                          "direction": "student_to_alumni"})
    assert r.status_code == 200
    assert r.json()["mode"] == "local"


def test_activate_requires_model_name(client, super_admin):
    prov = _create(client, super_admin, name="No Model Provider",
                   model_name=None)
    r = client.post(f"/api/ai/providers/{prov['id']}/activate",
                    headers=auth(super_admin), json={})
    assert r.status_code == 422
    assert _err(r)["code"] == "validation_error"


def test_provider_validation(client, super_admin):
    r = client.post("/api/ai/providers", headers=auth(super_admin), json={
        "name": "Bad URL", "base_url": "ftp://nope",
    })
    assert r.status_code == 422
    r = client.post("/api/ai/providers", headers=auth(super_admin), json={
        "name": "Bad Timeout", "base_url": "http://127.0.0.1:9/v1",
        "timeout_seconds": 1,
    })
    assert r.status_code == 422


def test_usage_endpoints_admin_only_and_scoped(client, institution, super_admin,
                                               student):
    assert client.get("/api/ai/usage", headers=auth(student)).status_code == 403
    assert client.get("/api/ai/usage/recent",
                      headers=auth(student)).status_code == 403
    r = client.get("/api/ai/usage", headers=auth(institution["admin"]))
    assert r.status_code == 200
    r = client.get("/api/ai/usage", headers=auth(super_admin))
    assert r.status_code == 200


def test_provider_archive_clears_defaults(client, super_admin, student):
    prov = _create(client, super_admin, name="Archive Provider")
    client.post(f"/api/ai/providers/{prov['id']}/activate",
                headers=auth(super_admin), json={})
    assert client.get("/api/ai/status", headers=auth(student)).json()["mode"] == "llm"
    r = client.delete(f"/api/ai/providers/{prov['id']}", headers=auth(super_admin))
    assert r.status_code == 200, r.text
    assert client.get("/api/ai/status", headers=auth(student)).json()["mode"] == "local"
