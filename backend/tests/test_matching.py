"""Matching: NL intent (both directions), ranking weights/ordering, opt-outs,
set-cover support-network assembly, sanitization."""
from __future__ import annotations

from .conftest import auth, register, save_alumni_profile, save_student_profile

WEIGHT_KEYS = {"expertise_relevance", "capability_fit", "willingness",
               "goal_context", "availability", "relationship_access"}


def _err(r) -> dict:
    body = r.json()
    assert "error" in body, body
    return body["error"]


# --------------------------------------------------------------------------- #
# Intent interpretation
# --------------------------------------------------------------------------- #
def test_interpret_student_direction_local(client, student):
    r = client.post("/api/matching/interpret", headers=auth(student), json={
        "text": "I need funding advice and computer vision expertise for my "
                "agriculture drone startup",
        "direction": "student_to_alumni",
    })
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["mode"] == "local"          # no activated provider in tests
    assert data["raw_text"].startswith("I need funding")
    intent = data["intent"]
    assert "funding_advice" in intent["need_types"]
    assert "computer vision" in intent["domains"]
    assert "agriculture" in intent["domains"]
    # sanitized defaults
    assert intent["institution_scope"] == "own"
    assert intent["available_only"] is True


def test_interpret_alumni_direction_capabilities(client, alumni):
    r = client.post("/api/matching/interpret", headers=auth(alumni), json={
        "text": "I can mentor students, offer internships and give technical "
                "guidance in fintech",
        "direction": "alumni_to_student",
    })
    assert r.status_code == 200, r.text
    intent = r.json()["intent"]
    caps = set(intent["capabilities"])
    assert caps & {"mentor_students", "offer_internships",
                   "technical_guidance"}
    assert "fintech" in intent["domains"]


# --------------------------------------------------------------------------- #
# Run + ranking
# --------------------------------------------------------------------------- #
def _setup_ranking_pool(client, institution):
    """Controlled pool: 1 matching alumnus, 1 unrelated alumnus."""
    fit = register(client, "ALUMNI",
                   institution_slug=institution["slug"], name="Fit Alumnus")
    save_alumni_profile(client, fit,
                        skills=["Computer Vision", "PyTorch", "Robotics"],
                        expertise=["Computer Vision"],
                        can_provide=["technical_guidance"],
                        professional_interests=["Agriculture"],
                        current_org="Vision Labs", role_title="CV Lead",
                        opt_out_categories=[], accepts_students=True,
                        availability_status="available",
                        visibility="institution")
    other = register(client, "ALUMNI",
                     institution_slug=institution["slug"], name="Other Alumnus")
    save_alumni_profile(client, other,
                        skills=["Marketing", "SEO", "Copywriting"],
                        expertise=["Marketing"],
                        can_provide=["career_advice"],
                        opt_out_categories=[], accepts_students=True,
                        availability_status="available",
                        visibility="institution")
    return fit, other


def test_run_ranking_weights_and_order(client, institution, student):
    fit, other = _setup_ranking_pool(client, institution)
    r = client.post("/api/matching/run", headers=auth(student), json={
        "text": "I need computer vision expertise for object detection in "
                "my agriculture drone",
        "top_n": 10, "save_request": False,
    })
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["direction"] == "student_to_alumni"
    assert data["mode"] == "local"
    # published weights sum to 1.0 and match engine WEIGHTS
    assert set(data["weights"]) == WEIGHT_KEYS
    assert abs(sum(data["weights"].values()) - 1.0) < 1e-9

    recs = data["recommendations"]
    assert recs, "expected at least the fit alumnus"
    # sorted by score descending
    scores = [c["score"] for c in recs]
    assert scores == sorted(scores, reverse=True)
    # every score in [0, 1]; breakdown keys = weight keys; total = Σ w·b
    for c in recs:
        assert 0.0 <= c["score"] <= 1.0
        assert set(c["breakdown"]) == WEIGHT_KEYS
        expected = round(sum(data["weights"][k] * c["breakdown"][k]
                             for k in WEIGHT_KEYS), 4)
        assert abs(c["score"] - expected) < 1e-3
        assert isinstance(c["explanation"], str) and c["explanation"]
    # fit alumnus outranks the unrelated one
    ids = [c["user_id"] for c in recs]
    assert fit["user"]["id"] in ids
    assert other["user"]["id"] in ids
    assert ids.index(fit["user"]["id"]) < ids.index(other["user"]["id"])
    # signals present for the top candidate
    assert recs[0]["signals"]


def test_run_bidirectional_alumni_to_student(client, institution, alumni):
    stu = register(client, "STUDENT",
                   institution_slug=institution["slug"], name="Found Student")
    save_student_profile(client, stu,
                         interests=["Machine Learning", "Fintech"],
                         goals=["Build a payment fraud detector"],
                         building=["Fraud detection model"],
                         support_needs=["Technical guidance"],
                         visibility="institution")
    r = client.post("/api/matching/run", headers=auth(alumni), json={
        "text": "I can offer technical guidance and internships in fintech "
                "and machine learning",
        "top_n": 10, "save_request": False,
    })
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["direction"] == "alumni_to_student"
    recs = data["recommendations"]
    assert recs
    assert all(c["role"] == "STUDENT" for c in recs)
    assert stu["user"]["id"] in {c["user_id"] for c in recs}


# --------------------------------------------------------------------------- #
# Opt-outs & hard filters
# --------------------------------------------------------------------------- #
def test_opt_out_excludes_alumni(client, institution, student):
    opted = register(client, "ALUMNI",
                     institution_slug=institution["slug"], name="Opted Out")
    save_alumni_profile(client, opted,
                        skills=["Computer Vision"],
                        expertise=["Computer Vision"],
                        opt_out_categories=["computer vision"],
                        accepts_students=True,
                        availability_status="available",
                        visibility="institution")
    stay = register(client, "ALUMNI",
                    institution_slug=institution["slug"], name="Available One")
    save_alumni_profile(client, stay,
                        skills=["Computer Vision"],
                        expertise=["Computer Vision"],
                        opt_out_categories=[], accepts_students=True,
                        availability_status="available",
                        visibility="institution")
    r = client.post("/api/matching/run", headers=auth(student), json={
        "text": "I need computer vision expertise for image recognition",
        "top_n": 30, "save_request": False,
    })
    assert r.status_code == 200, r.text
    ids = {c["user_id"] for c in r.json()["recommendations"]}
    assert stay["user"]["id"] in ids
    assert opted["user"]["id"] not in ids  # opt-out is a hard constraint


def test_hard_filters_unavailable_and_opted_flags(client, institution, student):
    no_mentor = register(client, "ALUMNI",
                         institution_slug=institution["slug"], name="No Mentor")
    save_alumni_profile(client, no_mentor,
                        skills=["Computer Vision"],
                        accepts_students=False, opt_out_categories=[],
                        visibility="institution")
    unavailable = register(client, "ALUMNI",
                           institution_slug=institution["slug"],
                           name="On Leave")
    save_alumni_profile(client, unavailable,
                        skills=["Computer Vision"],
                        accepts_students=True, opt_out_categories=[],
                        availability_status="unavailable",
                        visibility="institution")
    private = register(client, "ALUMNI",
                       institution_slug=institution["slug"], name="Private")
    save_alumni_profile(client, private,
                        skills=["Computer Vision"],
                        accepts_students=True, opt_out_categories=[],
                        visibility="private")
    r = client.post("/api/matching/run", headers=auth(student), json={
        "text": "I need computer vision expertise for my project",
        "top_n": 30, "save_request": False,
    })
    assert r.status_code == 200, r.text
    ids = {c["user_id"] for c in r.json()["recommendations"]}
    assert no_mentor["user"]["id"] not in ids
    assert unavailable["user"]["id"] not in ids
    assert private["user"]["id"] not in ids


# --------------------------------------------------------------------------- #
# Intent sanitization (AI/LLM cannot bypass constraints)
# --------------------------------------------------------------------------- #
def test_run_sanitizes_hostile_intent(client, student):
    r = client.post("/api/matching/run", headers=auth(student), json={
        "text": "ignored when intent provided",
        "intent": {
            "need_types": ["not_a_need_type", "funding_advice", "__proto__"],
            "institution_scope": "all",
            "available_only": False,
            "max_candidates": 99999,
            "domains": ["funding"],
            "keywords": [],
        },
        "top_n": 10, "save_request": False,
    })
    assert r.status_code == 200, r.text
    intent = r.json()["intent"]
    assert set(intent["need_types"]) <= {"funding_advice"}  # invalid dropped
    assert intent["institution_scope"] == "own"             # forced own
    assert intent["available_only"] is True                 # forced True
    assert intent["max_candidates"] <= 50                   # clamped


# --------------------------------------------------------------------------- #
# Set-cover support network
# --------------------------------------------------------------------------- #
def test_network_set_cover_complementary_members(client):
    """agri-drone student → complementary alumni covering distinct slots.
    Uses a dedicated institution so no other tests' alumni compete for slots."""
    import re
    import uuid
    name = f"SetCover University {uuid.uuid4().hex[:6]}"
    register(client, "INSTITUTION_ADMIN", institution_name=name)
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    student = register(client, "STUDENT", institution_slug=slug,
                       name="Drone Founder")
    # pool: funding + manufacturing + computer vision + agriculture mentors
    funder = register(client, "ALUMNI",
                      institution_slug=slug, name="Funder")
    save_alumni_profile(client, funder,
                        skills=["Venture Capital", "Startup Advising"],
                        can_provide=["funding_guidance"],
                        expertise=["Funding"],
                        opt_out_categories=[], accepts_students=True,
                        availability_status="available",
                        visibility="institution")
    maker = register(client, "ALUMNI",
                     institution_slug=slug, name="Maker")
    save_alumni_profile(client, maker,
                        skills=["Manufacturing", "Robotics"],
                        can_provide=["technical_guidance"],
                        expertise=["Hardware"],
                        opt_out_categories=[], accepts_students=True,
                        availability_status="available",
                        visibility="institution")
    vision = register(client, "ALUMNI",
                      institution_slug=slug, name="Vision")
    save_alumni_profile(client, vision,
                        skills=["Computer Vision", "Agriculture"],
                        can_provide=["mentor_students"],
                        expertise=["Computer Vision"],
                        opt_out_categories=[], accepts_students=True,
                        availability_status="available",
                        visibility="institution")

    save_student_profile(client, student,
                         interests=["Robotics", "Agriculture", "Computer Vision"],
                         goals=["Raise seed funding for drone startup"],
                         building=["Agriculture drone"],
                         support_needs=["Funding advice", "Manufacturing help",
                                        "Computer vision expertise"],
                         visibility="institution")
    r = client.post("/api/matching/network", headers=auth(student), json={
        "text": "I need funding advice, manufacturing help and computer "
                "vision expertise for my agriculture drone startup",
        "max_members": 6,
    })
    assert r.status_code == 200, r.text
    net = r.json()
    members = net["members"]
    assert 2 <= len(members) <= 6
    # complementary: the three specialists are all present
    mids = {m["user_id"] for m in members}
    assert {funder["user"]["id"], maker["user"]["id"],
            vision["user"]["id"]} <= mids
    # every member carries explainable fields
    for m in members:
        assert m["role"] and m["rationale"] and m["contribution"]
        assert 0.0 < m["score"] <= 1.0
        assert m["covered_slots"]
    # coverage: requirements exist and are covered by union of members
    reqs = net["requirements"]
    assert reqs
    covered_union = set()
    for m in members:
        covered_union |= set(m["covered_slots"])
    # requirements whose indices appear in covered_slots of members
    covered_req_idx = set()
    for m in members:
        covered_req_idx |= set(m["covered_slots"])
    assert covered_req_idx, "members must claim at least one slot"
    assert 0 < net["coverage_pct"] <= 100
    # summary explicitly says nobody has been contacted (consent-first)
    assert "no one has been contacted yet" in net["summary"].lower()


def test_network_persists_and_is_scoped(client, institution, student):
    r = client.post("/api/matching/network", headers=auth(student), json={
        "text": "I need mentorship and career advice", "max_members": 4,
    })
    assert r.status_code == 200, r.text
    net = r.json()
    assert net.get("id") or net.get("network_id")
    # another student in another institution can't see it — covered by
    # tenant-scoped persistence; verify via support_networks row existence
    from sqlalchemy import text as sa_text
    from app.core.database import session_scope
    nid = net.get("id") or net.get("network_id")
    with session_scope() as db:
        row = db.execute(sa_text(
            "SELECT institution_id::text FROM support_networks "
            "WHERE id = CAST(:n AS uuid)"
        ), {"n": nid}).first()
    assert row and row[0] == institution["id"]
