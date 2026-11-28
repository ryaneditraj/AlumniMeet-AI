"""Demo flow enrichment — showcase data built by exercising the REAL API.

Creates, over HTTP against a running server:
  • persisted match requests + recommendations (student and alumni directions)
  • support networks assembled by the live set-cover engine
  • introductions across their full lifecycle (pending / more-info /
    accepted / declined / withdrawn) with notifications and MATCHED_WITH edges
  • collaborations with progress + outcomes (participant-reported,
    admin-verified)

Run AFTER `python -m seed.seed` and BEFORE configuring an AI provider
(local mode — no provider should be active). Idempotent via /tmp marker;
pass --force to re-run.
"""
from __future__ import annotations

import json
import sys

import httpx

BASE = "http://127.0.0.1:8000"
PW = "DemoPass123!"
MARKER = "/tmp/alumnimeet_demo_flow_done"

ASKS = [
    "I need computer vision expertise and manufacturing guidance for my "
    "agriculture drone startup, plus funding advice.",
    "I want a cybersecurity mentor to help me break into a security analyst role.",
    "I am building a fintech budgeting app and need product management "
    "mentorship and industry introductions.",
    "I need research collaboration on machine learning efficiency and career "
    "advice for PhD applications.",
    "Looking for startup support and funding advice for my renewable energy venture.",
    "I need technical guidance on IoT systems and an internship this summer.",
    "I want mentorship in data science and a project review of my ML "
    "competition pipeline.",
    "I need industry introductions in healthcare AI and career advice on "
    "clinical product roles.",
    "I am building a chatbot for campus queries and need LLM technical "
    "guidance and project review.",
    "I need manufacturing help for my health-tracking wearable prototype "
    "and seed pitch office hours.",
    "I want mentorship in open source React development and a project review "
    "of my portfolio.",
    "I need fintech mentorship and an internship referral for next summer.",
]

OFFERS = [
    "I can mentor students, offer internships and give technical guidance "
    "in fintech and machine learning.",
    "I can provide funding guidance, startup advice and industry "
    "introductions for early-stage founders.",
    "I can offer career advice, project reviews and mentorship in "
    "cybersecurity and network security.",
    "I can review student projects and give technical guidance on "
    "computer vision and robotics.",
    "I can mentor on manufacturing, hardware prototyping and "
    "manufacturing help for hardware startups.",
]

INTRO_MSGS = [
    "I am preparing for roles in my field and would value your guidance "
    "on a study plan and mock interviews.",
    "I am building a project in your area of expertise and would "
    "appreciate a short mentorship conversation.",
    "Could you help me review my project plan and suggest practical next "
    "steps for the coming month?",
    "I would love your advice on breaking into your industry — happy to "
    "work around your schedule.",
    "My team needs guidance on hardware prototyping and I would value an "
    "hour of your time.",
    "I am exploring research opportunities and would appreciate your "
    "perspective on graduate paths.",
    "I admire your work at your company and would like mentorship on my "
    "startup idea.",
    "Could we connect about internship opportunities and what skills "
    "matter most on your team?",
    "I need a mentor for my capstone project and your background seems "
    "a perfect fit.",
    "I am switching career tracks and would value your advice on the "
    "fastest credible path in.",
    "Would you be open to reviewing my portfolio and giving brutal, "
    "honest feedback?",
    "I am preparing for technical interviews and would love two mock "
    "sessions with someone senior.",
    "I would like your advice on raising a small seed round for my "
    "campus startup.",
    "Please could you share how you moved from university into your "
    "current role?",
    "I am organizing a student project and need a manufacturing expert "
    "to sanity-check our prototype.",
    "Could you mentor my team through the final weeks of our hackathon "
    "build?",
    "I want to break into product management and would value a few "
    "conversations with you.",
    "Our research group could use your input on an edge-AI paper we are "
    "drafting.",
]

OUTCOME_TYPES = [
    "mentorship_completed",
    "internship_secured",
    "funding_guidance_received",
    "project_collaboration_initiated",
]

client = httpx.Client(base_url=BASE, timeout=90.0)
_tokens: dict[str, dict] = {}


def login(email: str) -> dict:
    import time
    if email not in _tokens:
        for attempt in range(5):
            r = client.post("/api/auth/login",
                            json={"email": email, "password": PW})
            if r.status_code == 429:  # auth rate limit — back off and retry
                time.sleep(2 * (attempt + 1))
                continue
            r.raise_for_status()
            _tokens[email] = {"Authorization":
                              f"Bearer {r.json()['access_token']}"}
            break
        else:
            raise RuntimeError(f"login retries exhausted for {email}")
    return _tokens[email]


def main() -> None:
    if "--force" not in sys.argv:
        try:
            with open(MARKER) as f:
                print(f"Already run ({f.read().strip()}) — use --force to redo.")
                return
        except FileNotFoundError:
            pass

    stats = {"runs": 0, "networks": 0, "intros": {}, "outcomes": 0,
             "verified": 0, "progress": 0}

    admin = login("admin@demoit.edu")

    def users(role: str) -> list[dict]:
        r = client.get(f"/api/admin/users?role={role}&limit=200",
                       headers=admin)
        r.raise_for_status()
        return [u for u in r.json()["users"]
                if u.get("institution_name") == "Demo Institute of Technology"]

    students = users("STUDENT")
    alumni = users("ALUMNI")
    assert len(students) >= 40 and len(alumni) >= 20, "seed data missing"
    print(f"flow: {len(students)} students, {len(alumni)} alumni available")

    # ------------------------------------------------------------------ #
    # 1. Matches + support networks through the live engines
    # ------------------------------------------------------------------ #
    for i, stu in enumerate([] if "--intros-only" in sys.argv
                            else students[:12]):
        h = login(stu["email"])
        ask = ASKS[i % len(ASKS)]
        r = client.post("/api/matching/run", headers=h, json={
            "text": ask, "top_n": 10, "save_request": True,
        })
        r.raise_for_status()
        stats["runs"] += 1
        r = client.post("/api/matching/network", headers=h, json={
            "text": ask, "max_members": 6,
        })
        r.raise_for_status()
        stats["networks"] += 1
        print(f"  run+network #{i + 1}: {stu['full_name']} -> "
              f"{len(r.json()['members'])} members, "
              f"{r.json()['coverage_pct']}% coverage")

    for i, alum in enumerate([] if "--intros-only" in sys.argv
                             else alumni[:5]):
        h = login(alum["email"])
        r = client.post("/api/matching/run", headers=h, json={
            "text": OFFERS[i % len(OFFERS)], "top_n": 10,
            "save_request": False,
        })
        r.raise_for_status()
        stats["runs"] += 1
        print(f"  alumni run #{i + 1}: {alum['full_name']} -> "
              f"{len(r.json()['recommendations'])} student matches")

    # ------------------------------------------------------------------ #
    # 2. Introduction lifecycle (creates notifications + graph edges)
    # ------------------------------------------------------------------ #
    plan = ([("pending", 6)] + [("more_info", 3)] + [("accepted", 5)]
            + [("declined", 3)] + [("withdrawn", 2)])
    accepted: list[tuple[str, str]] = []  # (collaboration_id, requester_email)
    si = ai = 0
    for outcome, count in plan:
        for _ in range(count):
            # rotate requesters so nobody hits the intro rate limit
            si += 1
            stu = students[(si * 7) % len(students)]
            # find a reachable alumnus (skip unavailable / rejects)
            target = None
            for _try in range(len(alumni)):
                cand = alumni[ai % len(alumni)]
                ai += 1
                r = client.post("/api/introductions",
                                headers=login(stu["email"]), json={
                                    "target_id": cand["id"],
                                    "message": INTRO_MSGS[
                                        (si + ai) % len(INTRO_MSGS)],
                                })
                if r.status_code == 201:
                    target = (cand, r.json()["id"])
                    break
                if r.status_code not in (403, 404, 409):
                    r.raise_for_status()
            if target is None:
                print("  ! no reachable target left, skipping")
                continue
            cand, iid = target
            th = login(cand["email"])
            if outcome == "pending":
                pass
            elif outcome == "more_info":
                r = client.post(f"/api/introductions/{iid}/respond",
                                headers=th, json={
                                    "action": "request_more_info",
                                    "response_message":
                                        "Thanks — could you share a bit more "
                                        "about what you have built so far?"})
                r.raise_for_status()
            elif outcome == "accepted":
                r = client.post(f"/api/introductions/{iid}/respond",
                                headers=th, json={
                                    "action": "accept",
                                    "response_message":
                                        "Happy to help — let's find a time."})
                r.raise_for_status()
                accepted.append((r.json()["collaboration_id"],
                                 stu["email"]))
            elif outcome == "declined":
                r = client.post(f"/api/introductions/{iid}/respond",
                                headers=th, json={"action": "decline"})
                r.raise_for_status()
            elif outcome == "withdrawn":
                r = client.post(f"/api/introductions/{iid}/withdraw",
                                headers=login(stu["email"]))
                r.raise_for_status()
            stats["intros"][outcome] = stats["intros"].get(outcome, 0) + 1

    # ------------------------------------------------------------------ #
    # 3. Outcomes + progress on accepted collaborations
    # ------------------------------------------------------------------ #
    for i, (collab, reporter_email) in enumerate(accepted[:4]):
        h = login(reporter_email)
        r = client.post(
            f"/api/introductions/collaborations/{collab}/outcomes",
            headers=h, json={
                "type": OUTCOME_TYPES[i % len(OUTCOME_TYPES)],
                "description": "Reported through the demo flow with concrete "
                               "results from this collaboration.",
                "feedback_rating": 5,
                "feedback_text": "Practical, responsive and genuinely useful.",
            })
        if r.status_code == 201:
            stats["outcomes"] += 1
            oid = r.json()["id"]
            if i == 0:  # admin verifies one for the verified-outcome count
                r2 = client.post(
                    f"/api/introductions/outcomes/{oid}/verify", headers=admin)
                if r2.status_code == 200:
                    stats["verified"] += 1
        if i < 2:
            r = client.patch(
                f"/api/introductions/collaborations/{collab}",
                headers=h, json={"progress_pct": 40 + i * 20})
            if r.status_code == 200:
                stats["progress"] += 1

    with open(MARKER, "w") as f:
        f.write("done")
    print("Demo flow complete:", json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
