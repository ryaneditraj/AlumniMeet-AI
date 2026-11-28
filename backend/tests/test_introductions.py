"""Introductions: consent flow, permissions, contact gating, outcomes,
verification, acceptance-is-not-outcome."""
from __future__ import annotations

from .conftest import auth, register, save_alumni_profile, save_student_profile


def _err(r) -> dict:
    body = r.json()
    assert "error" in body, body
    return body["error"]


def _pair(client, institution):
    """A student and a reachable alumnus in the session institution."""
    stu = register(client, "STUDENT",
                   institution_slug=institution["slug"], name="Intro Student")
    save_student_profile(client, stu, visibility="institution")
    alum = register(client, "ALUMNI",
                    institution_slug=institution["slug"], name="Intro Alumnus")
    save_alumni_profile(client, alum, accepts_students=True,
                        availability_status="available",
                        visibility="institution")
    return stu, alum


def _request(client, stu, alum, msg="Looking for mentorship on my drone startup."):
    return client.post("/api/introductions", headers=auth(stu), json={
        "target_id": alum["user"]["id"], "message": msg,
    })


def test_intro_request_validation(client, institution):
    stu, alum = _pair(client, institution)
    # message too short → 422
    r = client.post("/api/introductions", headers=auth(stu), json={
        "target_id": alum["user"]["id"], "message": "hi",
    })
    assert r.status_code == 422
    # self-intro → 422
    r = client.post("/api/introductions", headers=auth(stu), json={
        "target_id": stu["user"]["id"],
        "message": "This introduction targets myself and must fail.",
    })
    assert r.status_code == 422


def test_intro_permissions_respond_and_withdraw(client, institution):
    stu, alum = _pair(client, institution)
    other = register(client, "STUDENT",
                     institution_slug=institution["slug"], name="Bystander")
    save_student_profile(client, other, visibility="institution")

    r = _request(client, stu, alum)
    assert r.status_code == 201, r.text
    iid = r.json()["id"]
    assert r.json()["status"] == "pending"

    # duplicate pending request → 409
    r = _request(client, stu, alum)
    assert r.status_code == 409

    # requester cannot respond (only the target may)
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(stu),
                    json={"action": "accept"})
    assert r.status_code == 403
    # bystander (neither party) cannot respond
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(other),
                    json={"action": "accept"})
    assert r.status_code == 403
    # requester cannot withdraw someone else's? requester CAN withdraw pending
    # but only while pending; target cannot withdraw
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(alum),
                    json={"action": "accept"})
    assert r.status_code == 200, r.text
    # after accept: respond again → 409 (wrong status)
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(alum),
                    json={"action": "accept"})
    assert r.status_code == 409


def test_intro_contact_consent_gating(client, institution):
    """Contact info shared ONLY after target accepts; requester sees target
    contact only post-accept; target always sees requester contact."""
    stu, alum = _pair(client, institution)
    r = _request(client, stu, alum)
    iid = r.json()["id"]

    # before accept: requester sees NO counterpart contact
    r = client.get("/api/introductions", headers=auth(stu))
    mine = next(x for x in r.json()["introductions"] if x["id"] == iid)
    assert mine["status"] == "pending"
    assert not mine.get("counterpart_contact")
    assert mine["can_withdraw"] is True
    assert mine["can_respond"] is False

    # target sees requester contact (they must decide) + can_respond
    r = client.get("/api/introductions", headers=auth(alum))
    theirs = next(x for x in r.json()["introductions"] if x["id"] == iid)
    assert theirs["can_respond"] is True
    rc = theirs.get("counterpart_contact")
    assert rc == stu["email"]  # plain email string

    # target accepts → contact shared + collaboration created
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(alum),
                    json={"action": "accept",
                          "response_message": "Happy to help — let's talk."})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "accepted"
    assert body["collaboration_id"]
    assert body["shared_contact"]["email"] == alum["email"]

    # requester now sees target contact
    r = client.get("/api/introductions", headers=auth(stu))
    mine = next(x for x in r.json()["introductions"] if x["id"] == iid)
    assert mine["status"] == "accepted"
    assert mine["counterpart_contact"] == alum["email"]
    assert mine["can_respond"] is False
    assert mine["can_withdraw"] is False


def test_intro_withdraw_requester_only_while_pending(client, institution):
    stu, alum = _pair(client, institution)
    r = _request(client, stu, alum)
    iid = r.json()["id"]
    # target cannot withdraw
    r = client.post(f"/api/introductions/{iid}/withdraw", headers=auth(alum))
    assert r.status_code == 403
    # requester withdraws pending → withdrawn
    r = client.post(f"/api/introductions/{iid}/withdraw", headers=auth(stu))
    assert r.status_code == 200, r.text
    # respond after withdraw → 409
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(alum),
                    json={"action": "accept"})
    assert r.status_code == 409
    # withdraw again → 409 (wrong status)
    r = client.post(f"/api/introductions/{iid}/withdraw", headers=auth(stu))
    assert r.status_code == 409


def test_decline_and_request_more_info(client, institution):
    stu, alum = _pair(client, institution)
    r = _request(client, stu, alum)
    iid = r.json()["id"]
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(alum),
                    json={"action": "request_more_info",
                          "response_message": "Tell me more about the drone."})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "more_info_requested"
    # target can still respond (allowed status)
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(alum),
                    json={"action": "decline"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "declined"


def test_collaboration_outcome_permissions_and_verification(
        client, institution, super_admin):
    """Accept → collaboration; acceptance alone is NOT an outcome; participant
    records outcome (unverified); non-participant blocked; admin verifies."""
    stu, alum = _pair(client, institution)
    bystander = register(client, "STUDENT",
                         institution_slug=institution["slug"],
                         name="Outcome Bystander")
    save_student_profile(client, bystander, visibility="institution")

    r = _request(client, stu, alum)
    iid = r.json()["id"]
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(alum),
                    json={"action": "accept"})
    collab_id = r.json()["collaboration_id"]

    # collaborations list for participants
    r = client.get("/api/introductions/collaborations", headers=auth(stu))
    assert r.status_code == 200
    collabs = r.json()["collaborations"]
    mine = next(c for c in collabs if c["id"] == collab_id)
    # acceptance alone is not an outcome
    assert not mine.get("outcomes")

    # non-participant cannot record outcomes
    r = client.post(f"/api/introductions/collaborations/{collab_id}/outcomes",
                    headers=auth(bystander), json={
                        "type": "mentorship_completed",
                        "description": "Should be blocked for bystanders.",
                    })
    assert r.status_code == 403

    # participant records outcome; verified forced false even if requested
    r = client.post(f"/api/introductions/collaborations/{collab_id}/outcomes",
                    headers=auth(stu), json={
                        "type": "mentorship_completed",
                        "description": "Completed three mentoring sessions.",
                        "feedback_rating": 5,
                        "feedback_text": "Very helpful.",
                        "verified": True,  # must be ignored for non-admin
                    })
    assert r.status_code == 201, r.text
    outcome = r.json()
    assert outcome["id"]
    assert outcome["verified"] is False

    # non-participants cannot verify
    for ctx in (stu, alum):
        r = client.post(
            f"/api/introductions/outcomes/{outcome['id']}/verify", headers=auth(ctx))
        assert r.status_code in (403, 404)
        if r.status_code == 403:
            assert _err(r)["code"] == "forbidden"
    # institution admin CAN verify (same institution)
    r = client.post(
        f"/api/introductions/outcomes/{outcome['id']}/verify",
        headers=auth(institution["admin"]))
    assert r.status_code == 200, r.text

    # after verification the collaboration shows a verified outcome
    r = client.get("/api/introductions/collaborations", headers=auth(alum))
    collabs = r.json()["collaborations"]
    mine = next(c for c in collabs if c["id"] == collab_id)
    assert any(o.get("verified") for o in mine.get("outcomes", []))

    # super admin can also verify (cross-institution roles allowed)
    r = client.post(
        f"/api/introductions/outcomes/{outcome['id']}/verify",
        headers=auth(super_admin))
    assert r.status_code == 200

    # progress update by participant
    r = client.patch(f"/api/introductions/collaborations/{collab_id}",
                     headers=auth(stu), json={"progress_pct": 50})
    assert r.status_code == 200, r.text
    # progress update by non-participant → 403
    r = client.patch(f"/api/introductions/collaborations/{collab_id}",
                     headers=auth(bystander), json={"progress_pct": 10})
    assert r.status_code == 403


def test_outcome_validation(client, institution):
    stu, alum = _pair(client, institution)
    r = _request(client, stu, alum)
    iid = r.json()["id"]
    r = client.post(f"/api/introductions/{iid}/respond", headers=auth(alum),
                    json={"action": "accept"})
    collab_id = r.json()["collaboration_id"]
    # invalid type → 422
    r = client.post(f"/api/introductions/collaborations/{collab_id}/outcomes",
                    headers=auth(stu), json={"type": "made_up_type",
                                       "description": "x"})
    assert r.status_code == 422
    # invalid rating → 422
    r = client.post(f"/api/introductions/collaborations/{collab_id}/outcomes",
                    headers=auth(stu), json={"type": "other",
                                       "description": "x",
                                       "feedback_rating": 9})
    assert r.status_code == 422
