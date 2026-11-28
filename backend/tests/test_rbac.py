"""RBAC: role gates across admin, AI config, discovery, matching, profiles."""
from __future__ import annotations

from .conftest import auth, register


def test_admin_requires_roles(client, institution, super_admin, student, alumni):
    # anonymous
    assert client.get("/api/admin/overview").status_code == 401
    # student / alumni forbidden
    for ctx in (student, alumni):
        assert client.get("/api/admin/overview", headers=auth(ctx)).status_code == 403
        assert client.get("/api/admin/users", headers=auth(ctx)).status_code == 403
        assert client.get("/api/admin/audit-logs", headers=auth(ctx)).status_code == 403
    # institution admin allowed (own institution)
    r = client.get("/api/admin/overview", headers=auth(institution["admin"]))
    assert r.status_code == 200
    body = r.json()
    assert "counts" in body and "outcome_mix" in body and "recent_audit" in body
    assert set(body["counts"]) >= {"students", "alumni", "institutions"}
    # super admin allowed
    assert client.get("/api/admin/overview", headers=auth(super_admin)).status_code == 200


def test_super_admin_only_endpoints(client, institution, super_admin):
    # institutions list/create: super admin only
    assert client.get("/api/admin/institutions",
                      headers=auth(institution["admin"])).status_code == 403
    assert client.get("/api/admin/institutions", headers=auth(super_admin)).status_code == 200
    # user creation by super admin allowed (target institution required)
    import uuid
    r = client.post("/api/admin/users", headers=auth(super_admin), json={
        "email": f"rbac-{uuid.uuid4().hex[:8]}@example.com",
        "password": "TestPass123!",
        "full_name": "RBAC Created", "role": "STUDENT",
        "institution_id": institution["id"],
    })
    assert r.status_code == 201, r.text


def test_ai_config_super_admin_only(client, institution, super_admin, student):
    # provider CRUD: super admin only
    for ctx in (student, institution["admin"]):
        assert client.get("/api/ai/providers", headers=auth(ctx)).status_code == 403
        assert client.post("/api/ai/providers", headers=auth(ctx), json={
            "name": "nope", "base_url": "http://127.0.0.1:9/v1",
        }).status_code == 403
    assert client.get("/api/ai/providers", headers=auth(super_admin)).status_code == 200
    # AI status: any signed-in user
    assert client.get("/api/ai/status", headers=auth(student)).status_code == 200
    assert client.get("/api/ai/status").status_code == 401
    # usage: admins only
    assert client.get("/api/ai/usage", headers=auth(student)).status_code == 403
    assert client.get("/api/ai/usage",
                      headers=auth(institution["admin"])).status_code == 200
    assert client.get("/api/ai/usage", headers=auth(super_admin)).status_code == 200


def test_discovery_role_gates(client, institution, student, alumni):
    # students cannot browse the student directory
    assert client.get("/api/discovery/students", headers=auth(student)).status_code == 403
    # alumni / institution admin can
    assert client.get("/api/discovery/students",
                      headers=auth(institution["admin"])).status_code == 200
    assert client.get("/api/discovery/students", headers=auth(alumni)).status_code == 200
    # alumni directory: any signed-in user
    assert client.get("/api/discovery/alumni", headers=auth(student)).status_code == 200
    assert client.get("/api/discovery/alumni").status_code == 401


def test_matching_interpret_direction_gates(client, student, alumni):
    # student cannot run the alumni→student direction
    r = client.post("/api/matching/interpret", headers=auth(student),
                    json={"text": "I can mentor on cloud security",
                          "direction": "alumni_to_student"})
    assert r.status_code == 403
    # alumni cannot run the student→alumni direction
    r = client.post("/api/matching/interpret", headers=auth(alumni),
                    json={"text": "I need a mentor for my startup",
                          "direction": "student_to_alumni"})
    assert r.status_code == 403
    # each role runs its own direction
    r = client.post("/api/matching/interpret", headers=auth(student),
                    json={"text": "I need funding advice for my drone startup",
                          "direction": "student_to_alumni"})
    assert r.status_code == 200
    r = client.post("/api/matching/interpret", headers=auth(alumni),
                    json={"text": "I can offer internships in fintech",
                          "direction": "alumni_to_student"})
    assert r.status_code == 200
    assert r.json()["intent"]["capabilities"]  # capability extraction, not student intent


def test_network_role_gate(client, student, alumni):
    # network assembly is for students (and admins), not alumni
    r = client.post("/api/matching/network", headers=auth(alumni),
                    json={"text": "I need help"})
    assert r.status_code == 403
    r = client.post("/api/matching/network", headers=auth(student),
                    json={"text": "I need mentorship"})
    assert r.status_code == 200, r.text


def test_profile_put_role_gates(client, institution, student, alumni, super_admin):
    # student cannot PUT alumni profile and vice versa
    r = client.put("/api/profiles/alumni", headers=auth(student), json={
        "graduation_year": 2020, "skills": ["x"],
    })
    assert r.status_code in (403, 422), r.text  # role gate blocks the write
    r = client.put("/api/profiles/student", headers=auth(alumni), json={
        "program": "B.Tech", "department": "CSE", "graduation_year": 2027,
        "current_year": 3,
    })
    assert r.status_code in (403, 422), r.text
    # admins may PUT both (institution scope)
    r = client.put("/api/profiles/student", headers=auth(institution["admin"]), json={
        "program": "B.Tech", "department": "CSE", "graduation_year": 2027,
        "current_year": 3,
    })
    assert r.status_code == 200, r.text
    # invalid can_provide → 422
    r = client.put("/api/profiles/alumni", headers=auth(alumni), json={
        "graduation_year": 2019, "skills": ["Go"],
        "can_provide": ["not_a_capability"],
    })
    assert r.status_code == 422


def test_introductions_role_gate(client, super_admin, institution):
    # admins cannot create introductions (participant roles only)
    r = client.post("/api/introductions", headers=auth(institution["admin"]), json={
        "target_id": super_admin["user"]["id"],
        "message": "An administrator should not be able to send this intro.",
    })
    assert r.status_code == 403
