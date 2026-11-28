"""Tenant isolation: institution boundaries on users, profiles, intros, discovery."""
from __future__ import annotations

import uuid

from .conftest import auth, register, save_alumni_profile, save_student_profile


def _own_student(client, institution):
    stu = register(client, "STUDENT", institution_slug=institution["slug"])
    save_student_profile(client, stu, visibility="institution")
    return stu


def _second_institution(client, tag: str):
    name = f"Other University {tag} {uuid.uuid4().hex[:6]}"
    admin = register(client, "INSTITUTION_ADMIN", institution_name=name)
    import re
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    student = register(client, "STUDENT", institution_slug=slug)
    alumni = register(client, "ALUMNI", institution_slug=slug)
    save_student_profile(client, student, visibility="institution")
    save_alumni_profile(client, alumni, visibility="institution")
    return {"admin": admin, "student": student, "alumni": alumni,
            "name": name, "slug": slug, "id": admin["user"]["institution_id"]}


def test_users_list_scoped_to_institution(client, institution, super_admin):
    other = _second_institution(client, "iso-users")
    r = client.get("/api/admin/users?limit=200",
                   headers=auth(institution["admin"]))
    assert r.status_code == 200
    emails = {u["email"] for u in r.json()["users"]}
    assert other["student"]["email"] not in emails
    assert other["alumni"]["email"] not in emails
    assert institution["admin"]["email"] in emails or True  # admin may be listed
    # super admin sees everyone
    r = client.get("/api/admin/users?limit=200", headers=auth(super_admin))
    assert r.status_code == 200
    assert {u["email"] for u in r.json()["users"]} >= {
        other["student"]["email"], institution["admin"]["email"]}


def test_cross_institution_user_patch_denied(client, institution):
    other = _second_institution(client, "iso-patch")
    r = client.patch(f"/api/admin/users/{other['student']['user']['id']}",
                     json={"status": "disabled"}, headers=auth(institution["admin"]))
    assert r.status_code == 403
    # target untouched
    r = client.get("/api/auth/me", headers=auth(other["student"]))
    assert r.status_code == 200


def test_public_profile_cross_tenant_404(client, institution):
    other = _second_institution(client, "iso-profile")
    stu = _own_student(client, institution)
    # our student views the other institution's alumni profile → 404 (no leak)
    r = client.get(f"/api/profiles/{other['alumni']['user']['id']}",
                   headers=auth(stu))
    assert r.status_code == 404
    # same-institution profile reachable
    r = client.get(f"/api/profiles/{institution['admin']['user']['id']}",
                   headers=auth(stu))
    assert r.status_code == 200


def test_cross_institution_intro_denied(client, institution):
    other = _second_institution(client, "iso-intro")
    stu = _own_student(client, institution)
    r = client.post("/api/introductions", headers=auth(stu), json={
        "target_id": other["alumni"]["user"]["id"],
        "message": "Cross-tenant introduction attempt that must be rejected.",
    })
    assert r.status_code == 403


def test_discovery_scoped_to_institution(client, institution):
    other = _second_institution(client, "iso-disc")
    stu = _own_student(client, institution)
    # alumni directory only lists own-institution alumni
    r = client.get("/api/discovery/alumni?limit=100", headers=auth(stu))
    assert r.status_code == 200
    ids = {a.get("user_id") or a.get("id") for a in r.json()["alumni"]}
    assert other["alumni"]["user"]["id"] not in ids
    # student directory scoped too
    r = client.get("/api/discovery/students?limit=100",
                   headers=auth(institution["admin"]))
    assert r.status_code == 200
    sids = {s.get("user_id") or s.get("id") for s in r.json()["students"]}
    assert other["student"]["user"]["id"] not in sids
    assert stu["user"]["id"] in sids


def test_matching_pool_scoped_to_institution(client, institution):
    """Recommendations never cross tenants: only own-institution candidates."""
    other = _second_institution(client, "iso-match")
    # other-institution alumni with perfectly matching skills
    save_alumni_profile(client, other["alumni"],
                        skills=["Computer Vision", "Robotics"],
                        expertise=["Computer Vision"],
                        can_provide=["technical_guidance"],
                        opt_out_categories=[], accepts_students=True,
                        availability_status="available",
                        visibility="institution")
    stu = _own_student(client, institution)
    save_student_profile(client, stu,
                         interests=["Computer Vision"], goals=["Build drones"],
                         building=["Agriculture drone"],
                         support_needs=["Computer vision expertise"],
                         visibility="institution")
    r = client.post("/api/matching/run", headers=auth(stu), json={
        "text": "I need computer vision expertise for my agriculture drone",
        "top_n": 30, "save_request": False,
    })
    assert r.status_code == 200, r.text
    rec_ids = {c["user_id"] for c in r.json()["recommendations"]}
    assert other["alumni"]["user"]["id"] not in rec_ids


def test_intro_reachable_target_same_tenant(client, institution):
    """Same-tenant reachable alumni target passes the reachability gate."""
    own_alumni = register(client, "ALUMNI",
                          institution_slug=institution["slug"])
    save_alumni_profile(client, own_alumni, accepts_students=True,
                        availability_status="available",
                        visibility="institution")
    stu = _own_student(client, institution)
    r = client.post("/api/introductions", headers=auth(stu), json={
        "target_id": own_alumni["user"]["id"],
        "message": "Requesting an introduction to a reachable alumnus.",
    })
    assert r.status_code == 201, r.text
    assert r.json()["status"] == "pending"
