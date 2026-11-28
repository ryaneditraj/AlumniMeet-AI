"""Demo data seeder — ALL DATA IS FICTIONAL.

Seeds:
  • 3 institutions (one primary demo)
  • 100 students, 50 alumni, admins
  • departments, industries, skills, projects, opportunities
  • realistic graph edges (skills, expertise, needs, working-on…)
  • primary demo scenario: agricultural AI drone student needing
    computer vision + manufacturing + funding → 4 complementary alumni
  • bidirectional scenario: cybersecurity alumnus seeking students

Usage:  python -m seed.seed          (from backend/)
Idempotent: refuses to double-seed the demo institution.
"""
from __future__ import annotations

import json
import os
import random
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402

from app.core.database import get_engine, init_pgvector, session_scope  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from migrations.migrate import migrate  # noqa: E402

random.seed(42)  # deterministic fictional data

FICTIONAL_NOTE = "All demo data is fictional and generated for demonstration."

DEPARTMENTS = [
    "Computer Science", "Electronics & Communication", "Mechanical",
    "Civil", "Electrical", "Biotechnology", "Chemical", "Aerospace",
    "Mathematics", "Physics", "Management Studies", "Design",
]

INDUSTRIES = [
    "Information Technology", "FinTech", "Healthcare", "Manufacturing",
    "Agriculture", "Renewable Energy", "E-commerce", "EdTech",
    "Defence & Aerospace", "Banking", "Consulting", "Media",
]

SKILLS = [
    ("Python", "Programming"), ("JavaScript", "Programming"),
    ("TypeScript", "Programming"), ("Java", "Programming"),
    ("C++", "Programming"), ("Rust", "Programming"),
    ("React", "Web"), ("Next.js", "Web"), ("Node.js", "Web"),
    ("FastAPI", "Web"), ("GraphQL", "Web"),
    ("Machine Learning", "AI"), ("Deep Learning", "AI"),
    ("Computer Vision", "AI"), ("NLP", "AI"), ("LLMs", "AI"),
    ("PyTorch", "AI"), ("TensorFlow", "AI"), ("MLOps", "AI"),
    ("Cybersecurity", "Security"), ("Penetration Testing", "Security"),
    ("Network Security", "Security"), ("Cloud Security", "Security"),
    ("Linux", "Programming"),
    ("AWS", "Cloud"), ("Azure", "Cloud"), ("GCP", "Cloud"),
    ("Docker", "DevOps"), ("Kubernetes", "DevOps"), ("CI/CD", "DevOps"),
    ("Embedded Systems", "Hardware"), ("IoT", "Hardware"),
    ("PCB Design", "Hardware"), ("Robotics", "Hardware"),
    ("ROS", "Hardware"), ("Control Systems", "Hardware"),
    ("CAD", "Design"), ("SolidWorks", "Design"), ("3D Printing", "Manufacturing"),
    ("Manufacturing", "Manufacturing"), ("Supply Chain", "Manufacturing"),
    ("Fintech", "Business"), ("Blockchain", "Business"),
    ("Financial Modeling", "Business"), ("Fundraising", "Business"),
    ("Product Management", "Business"), ("Marketing", "Business"),
    ("UI/UX Design", "Design"), ("Figma", "Design"),
    ("Data Analysis", "Data"), ("SQL", "Data"), ("Power BI", "Data"),
    ("Agriculture", "Domain"), ("Drone Piloting", "Domain"),
    ("Sustainability", "Domain"), ("Healthcare IT", "Domain"),
]

FIRST_NAMES = [
    "Aarav", "Ananya", "Arjun", "Diya", "Ishaan", "Kavya", "Rohan", "Meera",
    "Vikram", "Priya", "Karthik", "Divya", "Aditya", "Sneha", "Rahul", "Nisha",
    "Amit", "Pooja", "Suresh", "Lakshmi", "Vivek", "Shreya", "Nikhil", "Tanvi",
    "Harsha", "Deepa", "Manoj", "Swathi", "Siddharth", "Ritu", "Farhan", "Zara",
    "Omkar", "Ira", "Yash", "Mira", "Dev", "Anika", "Ravi", "Sana",
]
LAST_NAMES = [
    "Sharma", "Patel", "Reddy", "Iyer", "Nair", "Gupta", "Singh", "Kumar",
    "Das", "Banerjee", "Rao", "Menon", "Joshi", "Chawla", "Verma", "Pillai",
    "Kulkarni", "Desai", "Mehta", "Shetty", "Bose", "Chatterjee", "Prasad",
    "Naidu", "Bhat", "Ghosh", "Saxena", "Trivedi", "Kapoor", "Malhotra",
]

ORGS = [
    "NexLabs", "Quantify", "Orbital Systems", "FinCore Technologies",
    "AgriSense Robotics", "Vantage Health", "BluePeak Energy", "CipherGate",
    "CloudNine Infotech", "Meridian Consulting", "SwiftCart", "EduNova",
    "AeroDynamics Pvt Ltd", "Trident Bank", "PixelForge Studio",
    "Helix Biotech", "SunGrid Solar", "Ironbridge Manufacturing",
    "NovaPay", "Zenith Data Works", "Crestline Ventures", "Kite Logistics",
]

ROLE_TITLES = [
    "Senior Software Engineer", "Engineering Manager", "Product Manager",
    "Data Scientist", "ML Engineer", "Security Analyst", "DevOps Lead",
    "Founder & CEO", "CTO", "Research Scientist", "Design Lead",
    "Investment Analyst", "Operations Head", "Hardware Engineer",
    "Cloud Architect", "QA Lead", "Technical Advisor", "Growth Lead",
]

STUDENT_PROGRAMS = [
    "B.Tech Computer Science", "B.Tech Electronics", "B.Tech Mechanical",
    "B.Tech Electrical", "M.Tech Computer Science", "B.Sc Data Science",
    "B.Des Interaction Design", "MBA", "B.Tech Biotechnology",
    "M.Tech Robotics", "B.Tech Aerospace", "M.Sc Mathematics",
]

INTERESTS_POOL = [
    "machine learning", "web development", "robotics", "cybersecurity",
    "fintech", "healthcare technology", "cloud computing", "data science",
    "product design", "entrepreneurship", "computer vision", "iot",
    "renewable energy", "blockchain", "game development", "ar/vr",
    "natural language processing", "embedded systems", "arithmetic",
    "quantum computing", "bioinformatics", "supply chain analytics",
]

GOALS_POOL = [
    "crack internships at product companies",
    "build a startup in deep tech",
    "publish a research paper",
    "switch into machine learning roles",
    "learn systems programming",
    "find a mentor in cybersecurity",
    "build a portfolio of full-stack projects",
    "prepare for global master's programs",
    "get guidance on fundraising for my venture",
    "understand manufacturing for my hardware prototype",
    "land a fintech role after graduation",
    "master interview preparation",
]

NEEDS_POOL = [
    "mentorship", "internship", "technical guidance", "career advice",
    "funding advice", "project collaboration", "industry introduction",
    "project review", "research collaboration",
]

CAPABILITIES_POOL = [
    "mentor_students", "offer_internships", "review_projects",
    "technical_guidance", "career_advice", "support_startups",
    "industry_introductions",
]
# Scenario-critical capability reserved for the demo narrative (funding advisor)
CAPABILITIES_POOL_SCENARIO_ONLY = ["funding_guidance"]
# Scenario-critical data reserved for the demo alumni so the flagship
# network-assembly scenario yields a deterministic, explainable result.
SCENARIO_CRITICAL_SKILLS = {"Computer Vision", "Manufacturing", "Robotics",
                            "Fundraising", "Machine Learning"}
RANDOM_SKILLS = [s for s in SKILLS if s[0] not in SCENARIO_CRITICAL_SKILLS]
SCENARIO_CRITICAL_INTERESTS = {"computer vision", "robotics", "machine learning"}
RANDOM_INTERESTS = [i for i in INTERESTS_POOL
                    if i not in SCENARIO_CRITICAL_INTERESTS]
SCENARIO_CRITICAL_ORGS = {"Ironbridge Manufacturing", "AgriSense Robotics"}
RANDOM_ORGS = [o for o in ORGS if o not in SCENARIO_CRITICAL_ORGS]
SCENARIO_CRITICAL_INDUSTRIES = {"Manufacturing"}
RANDOM_INDUSTRIES = [i for i in INDUSTRIES
                     if i not in SCENARIO_CRITICAL_INDUSTRIES]


def slug(name: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")


def _fill_showcase(db, inst, drone, cyber, alumni, student_ids) -> None:
    """A few matches, two networks, and a short introduction list.

    Enough that every screen has something to open. Not a second campus.
    """
    from app.services.ai.service import ai_service
    from app.services.matching.engine import MatchRequest, MatchingEngine
    from app.services.network_assembly.engine import network_assembly_engine

    engine = MatchingEngine()
    stories = [
        (drone, "I am launching an agricultural AI drone startup. I need computer "
         "vision expertise, manufacturing guidance and funding advice."),
        (cyber, "I want a cybersecurity mentor to help me become a security analyst."),
    ]
    for sid, raw in stories:
        intent, _ = ai_service.extract_student_intent(
            db, raw, user_id=sid, institution_id=inst
        )
        existing = db.execute(
            text(
                """
                SELECT id::text FROM student_requests
                WHERE student_id = CAST(:u AS uuid)
                ORDER BY created_at LIMIT 1
                """
            ),
            {"u": sid},
        ).scalar()
        request_id = existing
        if not request_id:
            row = db.execute(
                text(
                    """
                    INSERT INTO student_requests
                      (institution_id, student_id, raw_text, intent, mode, status)
                    VALUES (:i, CAST(:u AS uuid), :t, :n, 'local', 'confirmed')
                    RETURNING id::text
                    """
                ),
                {"i": inst, "u": sid, "t": raw, "n": json.dumps(intent.model_dump())},
            ).first()
            request_id = row.id
        candidates = engine.match(
            db,
            MatchRequest(
                direction="student_to_alumni",
                subject_id=sid,
                institution_id=inst,
                intent=intent,
                raw_text=raw,
            ),
            top_n=4,
            user_id=sid,
        )
        for cand in candidates:
            db.execute(
                text(
                    """
                    INSERT INTO recommendations
                      (institution_id, request_id, direction, subject_id, candidate_id,
                       score, score_breakdown, explanation, signals)
                    VALUES (:i, CAST(:r AS uuid), 'student_to_alumni',
                            CAST(:s AS uuid), CAST(:c AS uuid), :sc, :sb, :ex, :sg)
                    ON CONFLICT (request_id, candidate_id) DO NOTHING
                    """
                ),
                {
                    "i": inst, "r": request_id, "s": sid, "c": cand.user_id,
                    "sc": cand.score, "sb": json.dumps(cand.breakdown),
                    "ex": " ".join(cand.signals[:2]) or f"Relevant to {cand.name}'s profile.",
                    "sg": json.dumps(cand.signals),
                },
            )
        net = network_assembly_engine.assemble(
            db, subject_id=sid, institution_id=inst, intent=intent,
            raw_text=raw, max_members=4,
        )
        data = net.to_dict()
        nrow = db.execute(
            text(
                """
                INSERT INTO support_networks
                  (institution_id, request_id, student_id, title, summary,
                   requirements, coverage_pct, created_by_mode, status)
                VALUES (:i, CAST(:r AS uuid), CAST(:s AS uuid), :t, :sum,
                        :req, :cov, :mode, 'proposed')
                RETURNING id
                """
            ),
            {
                "i": inst, "r": request_id, "s": sid,
                "t": data["title"], "sum": data["summary"],
                "req": json.dumps(data["requirements"]),
                "cov": data["coverage_pct"], "mode": data["mode"],
            },
        ).first()
        for member in data["members"]:
            db.execute(
                text(
                    """
                    INSERT INTO support_network_members
                      (network_id, member_id, role, rationale, contribution, score)
                    VALUES (:n, CAST(:m AS uuid), :role, :rat, :con, :score)
                    ON CONFLICT DO NOTHING
                    """
                ),
                {
                    "n": str(nrow.id), "m": member["user_id"], "role": member["role"],
                    "rat": member["rationale"], "con": member["contribution"],
                    "score": member["score"],
                },
            )

    extras = [s for s in student_ids if s not in {drone, cyber}]
    intros = [
        (drone, alumni["Vikram Rao"], "pending", None,
         "Could we talk about the vision model for AgriSight?"),
        (drone, alumni["Meera Iyer"], "pending", None,
         "Would you look at how we might manufacture the airframe?"),
        (extras[0] if extras else cyber, alumni["Arjun Mehta"], "more_info_requested",
         "Happy to look — what have you built so far?",
         "I am preparing a seed pitch and would value your notes."),
        (extras[1] if len(extras) > 1 else cyber, alumni["Anika Bose"], "declined",
         "I am at capacity this month.",
         "Could you review my security lab write-up?"),
    ]
    for requester, target, status, response, message in intros:
        if requester == target:
            continue
        db.execute(
            text(
                """
                INSERT INTO introductions
                  (institution_id, requester_id, target_id, message, context,
                   status, response_message, responded_at)
                VALUES (:i, CAST(:r AS uuid), CAST(:t AS uuid), :m, '{}'::jsonb,
                        :st, :resp, CASE WHEN :st = 'pending' THEN NULL ELSE now() END)
                """
            ),
            {
                "i": inst, "r": requester, "t": target, "m": message,
                "st": status, "resp": response,
            },
        )
        if status == "pending":
            db.execute(
                text(
                    """
                    INSERT INTO notifications (user_id, type, title, body, link)
                    VALUES (CAST(:u AS uuid), 'introduction', 'New introduction request',
                            :b, '/introductions')
                    """
                ),
                {"u": target, "b": message},
            )


def main() -> None:
    engine = get_engine()
    init_pgvector(engine)
    migrate()

    with session_scope() as db:
        existing = db.execute(
            text("SELECT 1 FROM institutions WHERE slug = 'demo-institute-of-technology'")
        ).first()
        if existing:
            print("Seed data already present — nothing to do.")
            return

        # Same campus on every server, so a login on one machine still
        # finds Aarav's matches on the next.
        random.seed(9728)

        # ------------------------------------------------------------------ #
        # Institutions & reference data
        # ------------------------------------------------------------------ #
        inst_rows = {}
        for name, domain in [
            ("Demo Institute of Technology", "demoit.edu"),
            ("Riverdale College of Engineering", "riverdale.edu"),
            ("Sunrise University", "sunrise.edu"),
        ]:
            r = db.execute(
                text("INSERT INTO institutions (name, slug, domain) "
                     "VALUES (:n, :s, :d) RETURNING id"),
                {"n": name, "s": slug(name), "d": domain},
            ).first()
            inst_rows[name] = str(r.id)
        demo_inst = inst_rows["Demo Institute of Technology"]

        dept_ids = {}
        for d in DEPARTMENTS:
            r = db.execute(
                text("INSERT INTO departments (institution_id, name) "
                     "VALUES (:i, :n) RETURNING id"),
                {"i": demo_inst, "n": d},
            ).first()
            dept_ids[d] = str(r.id)
        for d in DEPARTMENTS[:6]:
            db.execute(
                text("INSERT INTO departments (institution_id, name) "
                     "VALUES (:i, :n) ON CONFLICT DO NOTHING"),
                {"i": inst_rows["Riverdale College of Engineering"], "n": d},
            )

        for ind in INDUSTRIES:
            db.execute(
                text("INSERT INTO industries (name) VALUES (:n) ON CONFLICT DO NOTHING"),
                {"n": ind},
            )

        skill_ids = {}
        for name, cat in SKILLS:
            r = db.execute(
                text("INSERT INTO skills (name, slug, category) VALUES (:n, :s, :c) "
                     "ON CONFLICT (slug) DO UPDATE SET category = EXCLUDED.category "
                     "RETURNING id"),
                {"n": name, "s": slug(name), "c": cat},
            ).first()
            skill_ids[name] = str(r.id)

        # ------------------------------------------------------------------ #
        # Admins
        # ------------------------------------------------------------------ #
        def make_user(email, name, role, inst, password="DemoPass123!"):
            user_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, email.strip().lower()))
            r = db.execute(
                text(
                    "INSERT INTO users (id, institution_id, email, password_hash, "
                    "full_name, role) VALUES (CAST(:id AS uuid), :i, :e, :p, :n, :r) "
                    "RETURNING id"
                ),
                {
                    "id": user_id, "i": inst, "e": email,
                    "p": hash_password(password), "n": name, "r": role,
                },
            ).first()
            return str(r.id)

        super_admin_id = make_user(
            "superadmin@alumnimeet.ai", "Ada Superadmin", "SUPER_ADMIN", None
        )
        # note: SUPER_ADMIN has institution_id NULL; AI config test uses this account
        db.execute(
            text("UPDATE users SET institution_id = NULL WHERE id = CAST(:u AS uuid)"),
            {"u": super_admin_id},
        )
        inst_admin_id = make_user(
            "admin@demoit.edu", "Priya Principal", "INSTITUTION_ADMIN", demo_inst
        )

        # ------------------------------------------------------------------ #
        # Helper: profile + edges + embedding
        # ------------------------------------------------------------------ #
        def add_graph_edge(inst, src_type, src_id, rel, dst_type, dst_id,
                           meta=None, source="seed", consent="not_required",
                           verification="unverified", created_by=None):
            db.execute(
                text(
                    """
                    INSERT INTO graph_edges
                      (institution_id, src_type, src_id, rel_type, dst_type, dst_id,
                       metadata, source, verification_status, consent_status, created_by)
                    VALUES (:i, :st, CAST(:sid AS uuid), :rel, :dt,
                            COALESCE(CAST(:did AS uuid), gen_random_uuid()),
                            :meta, :src, :ver, :con, CAST(:cb AS uuid))
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"i": inst, "st": src_type, "sid": src_id, "rel": rel,
                 "dt": dst_type, "did": str(dst_id) if dst_id else None,
                 "meta": json.dumps(meta or {}),
                 "src": source, "ver": verification, "con": consent,
                 "cb": created_by or src_id},
            )

        def embed_row(table, uid, blob):
            from app.services.ai.local_heuristic import embed_texts
            vec = embed_texts([blob])[0]
            db.execute(
                text(f"UPDATE {table} SET embedding = CAST(:v AS vector), "
                     "embedding_model='local-hashing-256', "
                     "embedding_updated_at=now() WHERE user_id = CAST(:u AS uuid)"),
                {"v": json.dumps(vec), "u": uid},
            )

        def _expand_student_row(inst: str, uid: str) -> None:
            """Random-but-realistic student profile + graph edges + embedding."""
            from app.services.ai.local_heuristic import embed_texts
            name = random.choice(FIRST_NAMES) + " " + random.choice(LAST_NAMES)
            dept = random.choice(DEPARTMENTS)
            interests = random.sample(INTERESTS_POOL, random.randint(2, 4))
            goals = random.sample(GOALS_POOL, random.randint(1, 3))
            needs = random.sample(NEEDS_POOL, random.randint(1, 3))
            building = random.sample(
                ["a portfolio website", "a chatbot for campus queries",
                 "a smart irrigation system", "a fintech budgeting app",
                 "a research paper draft", "an ML competition pipeline",
                 "a drone delivery simulator", "a health-tracking wearable"],
                random.randint(0, 2))
            program = random.choice(STUDENT_PROGRAMS)
            db.execute(
                text(
                    """
                    INSERT INTO student_profiles
                      (user_id, institution_id, program, department,
                       graduation_year, current_year, interests, goals,
                       building, support_needs, visibility, embedding,
                       embedding_model)
                    VALUES (CAST(:u AS uuid), :i, :prog, :dept, :gy, :cy,
                            :interests, :goals, :building, :needs, :vis,
                            CAST(:emb AS vector), 'local-hashing-256')
                    """
                ),
                {
                    "u": uid, "i": inst, "prog": program, "dept": dept,
                    "gy": random.randint(2025, 2029),
                    "cy": random.randint(1, 4),
                    "interests": json.dumps(interests),
                    "goals": json.dumps(goals),
                    "building": json.dumps(building),
                    "needs": json.dumps(needs),
                    "vis": random.choices(
                        ["institution", "public", "private"], [0.8, 0.15, 0.05])[0],
                    "emb": json.dumps(embed_texts(
                        [" ".join([program, dept] + interests + goals
                                  + needs + building)])[0]),
                },
            )
            for sk in random.sample([x for x, _ in SKILLS],
                                    random.randint(2, 4)):
                add_graph_edge(inst, "STUDENT", uid, "HAS_SKILL", "SKILL",
                               skill_ids[sk], {})
            for need in needs:
                add_graph_edge(inst, "STUDENT", uid, "NEEDS", "NEED", None,
                               {"need": need})
            if building:
                add_graph_edge(inst, "STUDENT", uid, "WORKING_ON", "PROJECT",
                               None, {"project": building[0]})

        # ------------------------------------------------------------------ #
        # Alumni (50)
        # ------------------------------------------------------------------ #
        alumni_ids: list[str] = []
        used_emails: set[str] = set()

        def email_for(name: str, i: int) -> str:
            base = slug(name).replace("-", ".")
            e = f"{base}{i}@alumni.demoit.edu"
            while e in used_emails:
                i += 1
                e = f"{base}{i}@alumni.demoit.edu"
            used_emails.add(e)
            return e

        # --- Primary scenario alumni (the 4 complementary experts + others) ---
        SCENARIO_ALUMNI = [
            {
                "name": "Vikram Rao", "grad": 2012, "dept": "Computer Science",
                "org": "Orbital Systems", "role": "Senior Computer Vision Engineer",
                "industry": "Information Technology",
                "skills": ["Computer Vision", "PyTorch", "Deep Learning", "Python", "Machine Learning"],
                "expertise": ["object detection", "edge AI", "model deployment"],
                "interests": ["drones", "computer vision", "edge AI"],
                "provide": ["mentor_students", "technical_guidance", "review_projects"],
                "email": "vikram.rao@alumni.demoit.edu",
            },
            {
                "name": "Meera Iyer", "grad": 2010, "dept": "Mechanical",
                "org": "Ironbridge Manufacturing", "role": "Head of Manufacturing",
                "industry": "Manufacturing",
                "skills": ["Manufacturing", "Supply Chain", "CAD", "3D Printing", "SolidWorks"],
                "expertise": ["DFM", "prototype-to-production", "vendor management"],
                "interests": ["hardware startups", "drones", "sustainability"],
                "provide": ["mentor_students", "technical_guidance", "industry_introductions"],
                "email": "meera.iyer@alumni.demoit.edu",
            },
            {
                "name": "Arjun Mehta", "grad": 2011, "dept": "Management Studies",
                "org": "Crestline Ventures", "role": "Principal",
                "industry": "Banking",
                "skills": ["Fundraising", "Financial Modeling", "Product Management", "Fintech"],
                "expertise": ["seed funding", "pitch coaching", "cap tables"],
                "interests": ["agritech", "deep tech", "startups"],
                "provide": ["funding_guidance", "support_startups", "career_advice"],
                "email": "arjun.mehta@alumni.demoit.edu",
            },
            {
                "name": "Lakshmi Nair", "grad": 2013, "dept": "Electronics & Communication",
                "org": "AgriSense Robotics", "role": "Co-founder & CTO",
                "industry": "Agriculture",
                "skills": ["Robotics", "Embedded Systems", "IoT", "Drone Piloting", "Python"],
                "expertise": ["agricultural drones", "field robotics", "sensor fusion"],
                "interests": ["agriculture", "computer vision", "hardware startups"],
                "provide": ["mentor_students", "support_startups", "technical_guidance",
                            "industry_introductions"],
                "email": "lakshmi.nair@alumni.demoit.edu",
            },
            {
                "name": "Farhan Sheikh", "grad": 2014, "dept": "Computer Science",
                "org": "CipherGate", "role": "Security Research Lead",
                "industry": "Information Technology",
                "skills": ["Cybersecurity", "Penetration Testing", "Network Security",
                           "Python", "Cloud Security"],
                "expertise": ["red teaming", "cloud security", "threat modelling"],
                "interests": ["cybersecurity", "student mentorship"],
                "provide": ["mentor_students", "career_advice", "offer_internships",
                            "review_projects"],
                "email": "farhan.sheikh@alumni.demoit.edu",
            },
            {
                "name": "Anika Bose", "grad": 2015, "dept": "Computer Science",
                "org": "CipherGate", "role": "Senior Security Engineer",
                "industry": "Information Technology",
                "skills": ["Cybersecurity", "Network Security", "Linux", "Python"],
                "expertise": ["SOC operations", "incident response"],
                "interests": ["cybersecurity"],
                "provide": ["mentor_students", "review_projects", "career_advice"],
                "email": "anika.bose@alumni.demoit.edu",
            },
        ]

        def create_alumni(spec: dict, idx: int) -> str:
            uid = make_user(spec["email"], spec["name"], "ALUMNI", demo_inst)
            db.execute(
                text(
                    """
                    INSERT INTO alumni_profiles
                      (user_id, institution_id, graduation_year, department,
                       current_org, role_title, industry, skills, expertise,
                       professional_interests, mentorship_preferences,
                       availability_status, available_hours_week, can_provide,
                       opt_out_categories, verified, verified_by, verified_at)
                    VALUES (CAST(:u AS uuid), :i, :gy, :dept, :org, :role, :ind,
                            :skills, :expertise, :interests, :prefs,
                            :avail, :hours, :provide, :optout, :ver,
                            CAST(:vb AS uuid), now())
                    """
                ),
                {
                    "u": uid, "i": demo_inst, "gy": spec["grad"], "dept": spec["dept"],
                    "org": spec["org"], "role": spec["role"], "ind": spec["industry"],
                    "skills": json.dumps([{"name": s} for s in spec["skills"]]),
                    "expertise": json.dumps(spec["expertise"]),
                    "interests": json.dumps(spec["interests"]),
                    "prefs": json.dumps({"topics": spec["interests"],
                                         "formats": ["1:1", "remote"],
                                         "cadence": "biweekly"}),
                    "avail": spec.get("availability", "available"),
                    "hours": spec.get("hours", 3),
                    "provide": json.dumps(spec["provide"]),
                    "optout": json.dumps(spec.get("opt_out", [])),
                    "ver": spec.get("verified", True),
                    "vb": inst_admin_id,
                },
            )
            # graph edges
            for s in spec["skills"]:
                add_graph_edge(demo_inst, "ALUMNI", uid, "HAS_EXPERTISE", "SKILL",
                               skill_ids[s], {"level": "expert"}, verification="verified")
            for c in spec["provide"]:
                add_graph_edge(demo_inst, "ALUMNI", uid, "CAN_PROVIDE", "NEED",
                               None, {"capability": c}, verification="verified")
            for ind in spec["interests"]:
                add_graph_edge(demo_inst, "ALUMNI", uid, "INTERESTED_IN", "INDUSTRY",
                               None, {"name": ind})
            add_graph_edge(demo_inst, "ALUMNI", uid, "WORKS_AT", "COMPANY", None,
                           {"company": spec["org"]}, verification="verified")
            add_graph_edge(demo_inst, "ALUMNI", uid, "BELONGS_TO", "DEPARTMENT",
                           dept_ids[spec["dept"]], {}, verification="verified")
            blob = " ".join([spec["role"], spec["org"], spec["industry"], spec["dept"]]
                            + spec["skills"] + spec["expertise"] + spec["interests"]
                            + spec["provide"])
            embed_row("alumni_profiles", uid, blob)
            alumni_ids.append(uid)
            return uid

        scenario_alumni_ids = {}
        for spec in SCENARIO_ALUMNI:
            scenario_alumni_ids[spec["name"]] = create_alumni(spec, 0)

        # Curated demo (SEED_FAST) keeps a small bench around the named story.
        # The full seed still builds the larger campus for local exploration.
        curated = os.environ.get("SEED_FAST", "").lower() in {"1", "true", "yes"}

        # remaining alumni (50 total → 44 more; 6 more when curated)
        for i in range(6 if curated else 44):
            name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            dept = random.choice(DEPARTMENTS)
            grad = random.randint(2005, 2022)
            n_skills = random.randint(3, 6)
            skills = [s for s, _ in random.sample(RANDOM_SKILLS, n_skills)]
            spec = {
                "name": name,
                "grad": grad,
                "dept": dept,
                "org": random.choice(RANDOM_ORGS),
                "role": random.choice(ROLE_TITLES),
                "industry": random.choice(RANDOM_INDUSTRIES),
                "skills": skills,
                "expertise": random.sample(
                    ["architecture", "mentoring", "hiring", "research", "delivery",
                     "scaling", "compliance", "growth", "automation", "quality"],
                    2),
                "interests": random.sample(RANDOM_INTERESTS, 2),
                "provide": random.sample(CAPABILITIES_POOL, random.randint(2, 4)),
                "email": email_for(name, i),
                "availability": random.choices(
                    ["available", "limited", "unavailable"], [0.7, 0.25, 0.05])[0],
                "hours": random.randint(1, 6),
                "verified": random.random() < 0.8,
                "opt_out": random.sample(
                    ["edtech", "media", "marketing", "recruiting"], random.randint(0, 1)),
            }
            create_alumni(spec, i)

        # ------------------------------------------------------------------ #
        # Students (100)
        # ------------------------------------------------------------------ #
        student_ids: list[str] = []

        # --- Primary scenario student: agricultural AI drone ---
        drone_student = make_user(
            "aarav.drone@students.demoit.edu", "Aarav Dronebuilder", "STUDENT", demo_inst
        )
        db.execute(
            text(
                """
                INSERT INTO student_profiles
                  (user_id, institution_id, program, department, graduation_year,
                   current_year, interests, goals, building, support_needs,
                   onboarding_answers, embedding, embedding_model)
                VALUES (CAST(:u AS uuid), :i, 'B.Tech Aerospace', 'Aerospace',
                        2027, 3,
                        :interests, :goals, :building, :needs, :answers,
                        CAST(:emb AS vector), 'local-hashing-256')
                """
            ),
            {
                "u": drone_student, "i": demo_inst,
                "interests": json.dumps(["computer vision", "robotics", "agriculture",
                                         "drones", "entrepreneurship"]),
                "goals": json.dumps(["launch an agricultural AI drone startup",
                                     "find mentors across vision, manufacturing and funding"]),
                "building": json.dumps(["AgriSight — an AI drone that detects crop "
                                        "disease from the air"]),
                "needs": json.dumps(["computer vision mentorship",
                                     "manufacturing guidance", "funding advice"]),
                "answers": json.dumps({
                    "studying": "B.Tech Aerospace, third year",
                    "building": "An agricultural AI drone for crop disease detection",
                    "needs": "Computer vision mentorship, manufacturing guidance "
                             "and funding advice for my startup",
                }),
                "emb": json.dumps(__import__("app.services.ai.local_heuristic",
                                             fromlist=["embed_texts"]).embed_texts(
                    ["B.Tech Aerospace robotics computer vision agriculture drones "
                     "agricultural AI drone startup crop disease detection "
                     "computer vision mentorship manufacturing guidance funding advice"])[0]),
            },
        )
        for s in ["Computer Vision", "Robotics", "Python", "Machine Learning",
                  "Embedded Systems", "Drone Piloting"]:
            add_graph_edge(demo_inst, "STUDENT", drone_student, "HAS_SKILL", "SKILL",
                           skill_ids[s], {}, verification="verified")
        for need, cap in [("computer vision mentorship", None),
                          ("manufacturing guidance", None),
                          ("funding advice", None)]:
            add_graph_edge(demo_inst, "STUDENT", drone_student, "NEEDS", "NEED",
                           None, {"need": need})
        add_graph_edge(demo_inst, "STUDENT", drone_student, "WORKING_ON", "PROJECT",
                       None, {"project": "AgriSight"})
        student_ids.append(drone_student)

        # --- Scenario student for bidirectional matching (cybersecurity) ---
        cyber_student = make_user(
            "diya.security@students.demoit.edu", "Diya Firewall", "STUDENT", demo_inst
        )
        db.execute(
            text(
                """
                INSERT INTO student_profiles
                  (user_id, institution_id, program, department, graduation_year,
                   current_year, interests, goals, building, support_needs,
                   embedding, embedding_model)
                VALUES (CAST(:u AS uuid), :i, 'B.Tech Computer Science',
                        'Computer Science', 2026, 4,
                        :interests, :goals, :building, :needs,
                        CAST(:emb AS vector), 'local-hashing-256')
                """
            ),
            {
                "u": cyber_student, "i": demo_inst,
                "interests": json.dumps(["cybersecurity", "network security",
                                         "capture the flag"]),
                "goals": json.dumps(["break into a security analyst role",
                                     "learn penetration testing properly"]),
                "building": json.dumps(["A CTF practice platform for beginners"]),
                "needs": json.dumps(["mentorship in cybersecurity",
                                     "internship in security"]),
                "emb": json.dumps(__import__("app.services.ai.local_heuristic",
                                             fromlist=["embed_texts"]).embed_texts(
                    ["cybersecurity network security penetration testing "
                     "security analyst mentorship internship"])[0]),
            },
        )
        for s in ["Cybersecurity", "Python", "Linux"]:
            add_graph_edge(demo_inst, "STUDENT", cyber_student, "HAS_SKILL", "SKILL",
                           skill_ids[s], {}, verification="verified")
        add_graph_edge(demo_inst, "STUDENT", cyber_student, "NEEDS", "NEED", None,
                       {"need": "cybersecurity mentorship"})
        student_ids.append(cyber_student)

        # --- Remaining students (100 total → 98 more; 8 more when curated) ---
        for i in range(8 if curated else 98):
            name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            dept = random.choice(DEPARTMENTS)
            uid = make_user(email_for(name, 1000 + i), name, "STUDENT", demo_inst)
            interests = random.sample(INTERESTS_POOL, random.randint(2, 4))
            goals = random.sample(GOALS_POOL, random.randint(1, 3))
            needs = random.sample(NEEDS_POOL, random.randint(1, 3))
            building = random.sample(
                ["a portfolio website", "a chatbot for campus queries",
                 "a smart irrigation system", "a fintech budgeting app",
                 "a research paper draft", "an ML competition pipeline",
                 "a drone delivery simulator", "a health-tracking wearable"],
                random.randint(0, 2))
            grad = random.randint(2025, 2029)
            program = random.choice(STUDENT_PROGRAMS)
            db.execute(
                text(
                    """
                    INSERT INTO student_profiles
                      (user_id, institution_id, program, department, graduation_year,
                       current_year, interests, goals, building, support_needs,
                       visibility, embedding, embedding_model)
                    VALUES (CAST(:u AS uuid), :i, :prog, :dept, :gy, :cy,
                            :interests, :goals, :building, :needs, :vis,
                            CAST(:emb AS vector), 'local-hashing-256')
                    """
                ),
                {
                    "u": uid, "i": demo_inst, "prog": program, "dept": dept,
                    "gy": grad, "cy": random.randint(1, 4),
                    "interests": json.dumps(interests),
                    "goals": json.dumps(goals),
                    "building": json.dumps(building),
                    "needs": json.dumps(needs),
                    "vis": random.choices(
                        ["institution", "public", "private"], [0.8, 0.15, 0.05])[0],
                    "emb": json.dumps(__import__("app.services.ai.local_heuristic",
                                                 fromlist=["embed_texts"]).embed_texts(
                        [" ".join([program, dept] + interests + goals + needs + building)])[0]),
                },
            )
            for s in random.sample([x for x, _ in SKILLS],
                                   random.randint(2, 4)):
                add_graph_edge(demo_inst, "STUDENT", uid, "HAS_SKILL", "SKILL",
                               skill_ids[s], {})
            for need in needs:
                add_graph_edge(demo_inst, "STUDENT", uid, "NEEDS", "NEED", None,
                               {"need": need})
            if building:
                add_graph_edge(demo_inst, "STUDENT", uid, "WORKING_ON", "PROJECT",
                               None, {"project": building[0]})
            student_ids.append(uid)

        # KNOWS edges among alumni (professional network)
        for _ in range(8 if curated else 60):
            a, b = random.sample(alumni_ids, 2)
            add_graph_edge(demo_inst, "ALUMNI", a, "KNOWS", "ALUMNI", b, {},
                           verification="unverified")

        # A few MENTORED history edges (verified outcomes)
        for s in random.sample(student_ids, 4 if curated else 10):
            a = random.choice(alumni_ids)
            add_graph_edge(demo_inst, "ALUMNI", a, "MENTORED", "STUDENT", s,
                           {"status": "historical"}, verification="verified",
                           consent="granted")

        # ------------------------------------------------------------------ #
        # Projects (student-owned)
        # ------------------------------------------------------------------ #
        projects = [
            ("AgriSight", "AI drone for crop disease detection", drone_student,
             "agriculture", ["Computer Vision", "Robotics"]),
            ("CTF Arena", "Beginner-friendly capture-the-flag platform",
             cyber_student, "cybersecurity", ["Cybersecurity", "React"]),
            ("CampusCopilot", "LLM assistant for campus administration",
             random.choice(student_ids), "machine learning", ["LLMs", "Python"]),
            ("SolarWatch", "Panel health monitor with edge ML",
             random.choice(student_ids), "renewable energy", ["IoT", "Machine Learning"]),
            ("PayLens", "Expense analytics for students",
             random.choice(student_ids), "fintech", ["Fintech", "Data Analysis"]),
        ]
        for title, summary, owner, domain, need_skills in projects:
            r = db.execute(
                text(
                    """
                    INSERT INTO projects (institution_id, owner_user_id, title,
                                          summary, domain, skills_needed, tags)
                    VALUES (:i, CAST(:o AS uuid), :t, :s, :d, :sk, :tg)
                    RETURNING id
                    """
                ),
                {"i": demo_inst, "o": owner, "t": title, "s": summary, "d": domain,
                 "sk": json.dumps(need_skills), "tg": json.dumps([domain])},
            ).first()
            add_graph_edge(demo_inst, "STUDENT", owner, "WORKING_ON", "PROJECT",
                           str(r.id), {"title": title}, verification="verified")

        # ------------------------------------------------------------------ #
        # Opportunities
        # ------------------------------------------------------------------ #
        opportunities = [
            ("Computer Vision Mentorship Cohort",
             "8-week 1:1 mentorship for students building CV projects",
             "mentorship", "computer vision",
             ["Computer Vision", "PyTorch"], scenario_alumni_ids["Vikram Rao"]),
            ("Hardware Prototype Review Clinic",
             "Monthly review sessions for student hardware prototypes",
             "mentorship", "manufacturing",
             ["Manufacturing", "CAD"], scenario_alumni_ids["Meera Iyer"]),
            ("Seed Pitch Office Hours",
             "Office hours for early-stage student founders preparing seed rounds",
             "funding", "startup",
             ["Fundraising", "Financial Modeling"], scenario_alumni_ids["Arjun Mehta"]),
            ("Agritech Robotics Internship (Summer)",
             "Internship at AgriSense Robotics working on field autonomy",
             "internship", "agriculture",
             ["Robotics", "Python"], scenario_alumni_ids["Lakshmi Nair"]),
            ("Cybersecurity Internship — Blue Team",
             "Paid internship supporting SOC operations at CipherGate",
             "internship", "cybersecurity",
             ["Cybersecurity", "Linux"], scenario_alumni_ids["Farhan Sheikh"]),
            ("Security Mentorship for CTF Teams",
             "Mentoring student CTF teams through national competitions",
             "mentorship", "cybersecurity",
             ["Cybersecurity", "Penetration Testing"],
             scenario_alumni_ids["Farhan Sheikh"]),
            ("Research Collaboration: Edge AI for Agriculture",
             "Joint research on efficient edge models for crop imaging",
             "research", "agriculture",
             ["Computer Vision", "Machine Learning"],
             scenario_alumni_ids["Vikram Rao"]),
            ("FinTech Product Internship",
             "Product internship at NovaPay for aspiring PMs",
             "internship", "fintech",
             ["Product Management", "Fintech"], None),
        ]
        opp_ids = []
        for title, summary, otype, domain, skills, publisher in opportunities:
            pub = publisher or random.choice(alumni_ids)
            r = db.execute(
                text(
                    """
                    INSERT INTO opportunities (institution_id, publisher_id, title,
                                              summary, description, type, domain,
                                              skills_required, location)
                    VALUES (:i, CAST(:p AS uuid), :t, :s, :d, :ty, :dom, :sk, 'Remote')
                    RETURNING id
                    """
                ),
                {"i": demo_inst, "p": pub, "t": title, "s": summary,
                 "d": summary + "\n\nApply with a short note about your goals.",
                 "ty": otype, "dom": domain, "sk": json.dumps(skills)},
            ).first()
            opp_ids.append(str(r.id))
            add_graph_edge(demo_inst, "ALUMNI", pub, "PUBLISHED", "OPPORTUNITY",
                           str(r.id), {}, verification="verified")

        # ------------------------------------------------------------------ #
        # Demo scenario artifacts: student request + pre-computed network intent
        # ------------------------------------------------------------------ #
        drone_request_text = (
            "I am launching an agricultural AI drone startup. I need computer "
            "vision expertise, manufacturing guidance and funding advice."
        )
        db.execute(
            text(
                """
                INSERT INTO student_requests
                  (institution_id, student_id, raw_text, intent, mode, status)
                VALUES (:i, CAST(:u AS uuid), :t, :n, 'local', 'confirmed')
                """
            ),
            {
                "i": demo_inst, "u": drone_student, "t": drone_request_text,
                "n": json.dumps({
                    "need_types": ["technical_guidance", "manufacturing_help",
                                   "funding_advice", "mentorship"],
                    "domains": ["agriculture", "manufacturing", "funding",
                                "startup", "computer vision"],
                    "skills_required": ["computer vision", "manufacturing", "funding"],
                    "goals": ["launch an agricultural AI drone startup"],
                    "preferences": [], "timeline": "unspecified",
                    "keywords": ["agricultural", "drone", "startup", "vision",
                                 "manufacturing", "funding"],
                    "institution_scope": "own", "available_only": True,
                    "max_candidates": 20,
                }),
            },
        )
        cyber_request_text = (
            "I want to find a cybersecurity mentor to guide me toward a "
            "security analyst role."
        )
        db.execute(
            text(
                """
                INSERT INTO student_requests
                  (institution_id, student_id, raw_text, intent, mode, status)
                VALUES (:i, CAST(:u AS uuid), :t, :n, 'local', 'confirmed')
                """
            ),
            {
                "i": demo_inst, "u": cyber_student, "t": cyber_request_text,
                "n": json.dumps({
                    "need_types": ["mentorship", "career_advice"],
                    "domains": ["cybersecurity"],
                    "skills_required": ["cybersecurity", "network security"],
                    "goals": ["break into a security analyst role"],
                    "preferences": [], "timeline": "unspecified",
                    "keywords": ["cybersecurity", "mentor", "analyst"],
                    "institution_scope": "own", "available_only": True,
                    "max_candidates": 20,
                }),
            },
        )

        # Alumni-side offering statement (bidirectional demo)
        db.execute(
            text(
                """
                INSERT INTO student_requests
                  (institution_id, student_id, raw_text, intent, mode, status)
                VALUES (:i, CAST(:u AS uuid), :t, :n, 'local', 'confirmed')
                """
            ),
            {
                "i": demo_inst, "u": scenario_alumni_ids["Farhan Sheikh"],
                "t": "I can mentor students interested in cybersecurity, offer "
                     "internships and review their security projects.",
                "n": json.dumps({
                    "need_types": ["mentorship", "internship", "project_review"],
                    "domains": ["cybersecurity"],
                    "skills_required": ["cybersecurity"],
                    "goals": ["mentor cybersecurity students"],
                    "preferences": [], "timeline": "unspecified",
                    "keywords": ["cybersecurity", "mentor", "internship", "review"],
                    "institution_scope": "own", "available_only": True,
                    "max_candidates": 20,
                }),
            },
        )

        # ------------------------------------------------------------------ #
        # A completed collaboration + verified outcome (real flow artifacts)
        # ------------------------------------------------------------------ #
        intro = db.execute(
            text(
                """
                INSERT INTO introductions
                  (institution_id, requester_id, target_id, message, context,
                   status, responded_at)
                VALUES (:i, CAST(:r AS uuid), CAST(:t AS uuid), :m, :ctx,
                        'accepted', now() - interval '60 days')
                RETURNING id
                """
            ),
            {
                "i": demo_inst, "r": cyber_student,
                "t": scenario_alumni_ids["Farhan Sheikh"],
                "m": "I am preparing for security analyst roles and would value "
                     "your guidance on a study plan and mock interviews.",
                "ctx": json.dumps({"goal": "Security analyst preparation"}),
            },
        ).first()
        collab = db.execute(
            text(
                """
                INSERT INTO collaborations
                  (institution_id, introduction_id, title, goal,
                   expected_contribution, status, progress_pct)
                VALUES (:i, CAST(:c AS uuid), 'Security analyst mentorship',
                        'Prepare Diya for security analyst interviews',
                        'Monthly mock interviews + study plan',
                        'active', 60)
                RETURNING id
                """
            ),
            {"i": demo_inst, "c": str(intro.id)},
        ).first()
        for uid, role in ((cyber_student, "requester"),
                          (scenario_alumni_ids["Farhan Sheikh"], "target")):
            db.execute(
                text("INSERT INTO collaboration_participants "
                     "(collaboration_id, user_id, role) "
                     "VALUES (CAST(:c AS uuid), CAST(:u AS uuid), :r)"),
                {"c": str(collab.id), "u": uid, "r": role},
            )
        db.execute(
            text(
                """
                INSERT INTO outcomes
                  (institution_id, collaboration_id, type, description,
                   reported_by, verified, verified_by, feedback_rating, feedback_text)
                VALUES (:i, CAST(:c AS uuid), 'mentorship_completed',
                        'Completed a 6-week interview preparation mentorship',
                        CAST(:u AS uuid), true, CAST(:v AS uuid), 5,
                        'Extremely practical guidance and fast feedback.')
                """
            ),
            {"i": demo_inst, "c": str(collab.id), "u": scenario_alumni_ids["Farhan Sheikh"],
             "v": inst_admin_id},
        )

        # ------------------------------------------------------------------ #
        # Notifications sample
        # ------------------------------------------------------------------ #
        db.execute(
            text(
                "INSERT INTO notifications (user_id, type, title, body, link) "
                "VALUES (CAST(:u AS uuid), 'welcome', 'Welcome to AlumniMeet AI', "
                "'Complete your profile to receive better matches.', '/onboarding')"
            ),
            {"u": drone_student},
        )

        _fill_showcase(
            db, demo_inst, drone_student, cyber_student, scenario_alumni_ids, student_ids
        )

        if os.environ.get("SEED_FAST", "").lower() in {"1", "true", "yes"}:
            print("Curated demo seed — named story plus a small bench.")
            print("Demo accounts: superadmin@alumnimeet.ai / DemoPass123! (SUPER_ADMIN)")
            print("             admin@demoit.edu / DemoPass123! (INSTITUTION_ADMIN)")
            return

        # ================================================================== #
        # DEMO EXPANSION — showcase volume for demos (fresh DB only)
        # ================================================================== #
        river_id = inst_rows["Riverdale College of Engineering"]
        sun_id = inst_rows["Sunrise University"]
        river_admin = make_user("admin@riverdale.edu", "Rachel Rivera",
                                "INSTITUTION_ADMIN", river_id)
        sun_admin = make_user("admin@sunrise.edu", "Sam Sunfield",
                              "INSTITUTION_ADMIN", sun_id)

        dept_map = {"demo": dept_ids}
        for key, inst in (("river", river_id), ("sun", sun_id)):
            dept_map[key] = {
                r.name: str(r.id) for r in db.execute(
                    text("SELECT id, name FROM departments WHERE institution_id = :i"),
                    {"i": inst},
                ).mappings().all()
            }

        def expand_alumni(inst, inst_key, email, name, spec, verifier):
            uid = make_user(email, name, "ALUMNI", inst)
            db.execute(
                text(
                    """
                    INSERT INTO alumni_profiles
                      (user_id, institution_id, graduation_year, department,
                       current_org, role_title, industry, skills, expertise,
                       professional_interests, mentorship_preferences,
                       availability_status, available_hours_week, can_provide,
                       opt_out_categories, verified, verified_by, verified_at)
                    VALUES (CAST(:u AS uuid), :i, :gy, :dept, :org, :role, :ind,
                            :skills, :expertise, :interests, :prefs,
                            :avail, :hours, :provide, :optout, :ver,
                            CAST(:vb AS uuid), now())
                    """
                ),
                {
                    "u": uid, "i": inst, "gy": spec["grad"], "dept": spec["dept"],
                    "org": spec["org"], "role": spec["role"], "ind": spec["industry"],
                    "skills": json.dumps([{"name": s} for s in spec["skills"]]),
                    "expertise": json.dumps(spec["expertise"]),
                    "interests": json.dumps(spec["interests"]),
                    "prefs": json.dumps({"topics": spec["interests"],
                                         "formats": ["1:1", "remote"],
                                         "cadence": "biweekly"}),
                    "avail": spec.get("availability", "available"),
                    "hours": spec.get("hours", 3),
                    "provide": json.dumps(spec["provide"]),
                    "optout": json.dumps(spec.get("opt_out", [])),
                    "ver": spec.get("verified", True),
                    "vb": verifier,
                },
            )
            for s in spec["skills"]:
                if s in skill_ids:
                    add_graph_edge(inst, "ALUMNI", uid, "HAS_EXPERTISE", "SKILL",
                                   skill_ids[s], {"level": "expert"},
                                   verification="verified")
            for c in spec["provide"]:
                add_graph_edge(inst, "ALUMNI", uid, "CAN_PROVIDE", "NEED",
                               None, {"capability": c}, verification="verified")
            for ind in spec["interests"]:
                add_graph_edge(inst, "ALUMNI", uid, "INTERESTED_IN", "INDUSTRY",
                               None, {"name": ind})
            add_graph_edge(inst, "ALUMNI", uid, "WORKS_AT", "COMPANY", None,
                           {"company": spec["org"]}, verification="verified")
            dmap = dept_map[inst_key]
            if spec["dept"] in dmap:
                add_graph_edge(inst, "ALUMNI", uid, "BELONGS_TO", "DEPARTMENT",
                               dmap[spec["dept"]], {}, verification="verified")
            blob = " ".join([spec["role"], spec["org"], spec["industry"],
                             spec["dept"]] + spec["skills"] + spec["expertise"]
                            + spec["interests"] + spec["provide"])
            embed_row("alumni_profiles", uid, blob)
            (alumni_ids if inst == demo_inst else
             river_alumni_ids if inst == river_id else sun_alumni_ids).append(uid)
            return uid

        river_alumni_ids: list[str] = []
        sun_alumni_ids: list[str] = []
        used_emails.update(
            r.email for r in db.execute(
                text("SELECT email FROM users")).mappings().all())

        def expand_email(local, domain, n):
            e = f"{local}{n}@{domain}"
            while e in used_emails:
                n += 1
                e = f"{local}{n}@{domain}"
            used_emails.add(e)
            return e

        def random_alumni_spec(i, domain_tag):
            name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            dept = random.choice(DEPARTMENTS)
            n_skills = random.randint(3, 6)
            skills = [s for s, _ in random.sample(RANDOM_SKILLS, n_skills)]
            local = slug(name).replace("-", ".")
            return name, {
                "grad": random.randint(2005, 2022), "dept": dept,
                "org": random.choice(RANDOM_ORGS),
                "role": random.choice(ROLE_TITLES),
                "industry": random.choice(RANDOM_INDUSTRIES),
                "skills": skills,
                "expertise": random.sample(
                    ["architecture", "mentoring", "hiring", "research",
                     "delivery", "scaling", "compliance", "growth",
                     "automation", "quality"], 2),
                "interests": random.sample(RANDOM_INTERESTS, 2),
                "provide": random.sample(CAPABILITIES_POOL,
                                         random.randint(2, 4)),
                "availability": random.choices(
                    ["available", "limited", "unavailable"], [0.85, 0.12, 0.03])[0],
                "hours": random.randint(2, 6),
                "verified": random.random() < 0.8,
                "opt_out": random.sample(
                    ["edtech", "media", "marketing", "recruiting"],
                    random.randint(0, 1)),
            }, expand_email(local, domain_tag, i)

        # --- Demo Institute: +80 alumni, +120 students ---
        for i in range(80):
            aname, spec, em = random_alumni_spec(500 + i, "alumni.demoit.edu")
            expand_alumni(demo_inst, "demo", em, aname, spec, inst_admin_id)
        for i in range(120):
            name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            uid = make_user(expand_email(slug(name).replace("-", "."),
                                         "students.demoit.edu", 2000 + i),
                            name, "STUDENT", demo_inst)
            _expand_student_row(demo_inst, uid)
            student_ids.append(uid)

        # --- Riverdale: +25 alumni, +50 students ---
        for i in range(25):
            _, spec, em = random_alumni_spec(i, "alumni.riverdale.edu")
            expand_alumni(river_id, "river", em,
                          f"{slug(em.split('@')[0]).replace('.', ' ').title()}",
                          spec, river_admin)
        river_students: list[str] = []
        for i in range(50):
            name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            uid = make_user(expand_email(slug(name).replace("-", "."),
                                         "students.riverdale.edu", 3000 + i),
                            name, "STUDENT", river_id)
            _expand_student_row(river_id, uid)
            river_students.append(uid)

        # --- Sunrise: +25 alumni, +50 students ---
        for i in range(25):
            _, spec, em = random_alumni_spec(i, "alumni.sunrise.edu")
            expand_alumni(sun_id, "sun", em,
                          f"{slug(em.split('@')[0]).replace('.', ' ').title()}",
                          spec, sun_admin)
        sun_students: list[str] = []
        for i in range(50):
            name = f"{random.choice(FIRST_NAMES)} {random.choice(LAST_NAMES)}"
            uid = make_user(expand_email(slug(name).replace("-", "."),
                                         "students.sunrise.edu", 4000 + i),
                            name, "STUDENT", sun_id)
            _expand_student_row(sun_id, uid)
            sun_students.append(uid)

        # --- Denser professional graph (real, profile-derived edges) ---
        for _ in range(120):
            a, b = random.sample(alumni_ids, 2)
            add_graph_edge(demo_inst, "ALUMNI", a, "KNOWS", "ALUMNI", b, {},
                           verification="unverified")
        for pool, inst in ((river_alumni_ids, river_id),
                           (sun_alumni_ids, sun_id)):
            for _ in range(30):
                a, b = random.sample(pool, 2)
                add_graph_edge(inst, "ALUMNI", a, "KNOWS", "ALUMNI", b, {},
                               verification="unverified")
        for s in random.sample(student_ids, 15):
            a = random.choice(alumni_ids)
            add_graph_edge(demo_inst, "ALUMNI", a, "MENTORED", "STUDENT", s,
                           {"status": "historical"}, verification="verified",
                           consent="granted")
        # The seeded collaboration has a real consent-backed relationship edge
        db.execute(
            text(
                """
                INSERT INTO graph_edges
                  (institution_id, src_type, src_id, rel_type, dst_type, dst_id,
                   metadata, source, verification_status, consent_status, created_by)
                SELECT CAST(:i AS uuid), 'STUDENT', i.requester_id, 'MATCHED_WITH',
                       'ALUMNI', i.target_id,
                       jsonb_build_object('via', 'introduction',
                                          'intro_id', i.id::text),
                       'seed', 'verified', 'granted', i.requester_id
                FROM introductions i
                WHERE i.status = 'accepted'
                ON CONFLICT DO NOTHING
                """
            ),
            {"i": demo_inst},
        )

        # --- More opportunities across all three institutions ---
        more_opps = [
            ("AI Research Mentorship Program", "mentorship", "machine learning",
             ["Machine Learning", "Python"], "demo"),
            ("Startup Legal Clinic", "mentorship", "startup",
             ["Legal", "Compliance"], "demo"),
            ("Data Science Internship — Remote", "internship", "data science",
             ["Python", "Data Analysis"], "demo"),
            ("Women in Tech Leadership Circle", "mentorship", "career",
             ["Leadership", "Career Advice"], "demo"),
            ("Open Source Mentorship Sprint", "mentorship", "open source",
             ["Git", "React"], "demo"),
            ("Hardware Accelerator Cohort", "internship", "robotics",
             ["Robotics", "Embedded Systems"], "demo"),
            ("Climate Tech Pitch Day", "funding", "renewable energy",
             ["Pitching", "Fundraising"], "river"),
            ("Riverdale Industry Night", "mentorship", "career",
             ["Networking", "Career Advice"], "river"),
            ("Embedded Systems Internship", "internship", "iot",
             ["Embedded Systems", "C"], "river"),
            ("Sunrise Research Grant", "research", "machine learning",
             ["Research", "Paper Writing"], "sun"),
            ("Product Management Workshop", "mentorship", "fintech",
             ["Product Management", "Fintech"], "sun"),
            ("Global Hackathon Team Pairing", "collaboration", "developer tools",
             ["React", "Python"], "sun"),
        ]
        opp_pools = {"demo": alumni_ids, "river": river_alumni_ids,
                     "sun": sun_alumni_ids}
        for title, otype, domain, skills, key in more_opps:
            inst = {"demo": demo_inst, "river": river_id, "sun": sun_id}[key]
            pub = random.choice(opp_pools[key])
            r = db.execute(
                text(
                    """
                    INSERT INTO opportunities (institution_id, publisher_id, title,
                                              summary, description, type, domain,
                                              skills_required, location)
                    VALUES (:i, CAST(:p AS uuid), :t, :s, :d, :ty, :dom, :sk,
                            'Remote')
                    RETURNING id
                    """
                ),
                {"i": inst, "p": pub, "t": title,
                 "s": f"{title} — open to {domain} students at this institution.",
                 "d": f"{title}\n\nApply with a short note about your goals.",
                 "ty": otype, "dom": domain, "sk": json.dumps(skills)},
            ).first()
            opp_ids.append(str(r.id))
            add_graph_edge(inst, "ALUMNI", pub, "PUBLISHED", "OPPORTUNITY",
                           str(r.id), {}, verification="verified")

        # Super-admin bootstrap note: mark super admin with a known institution? No —
        # SUPER_ADMIN stays institution-agnostic by design.
        print(FICTIONAL_NOTE)
        print(f"Seeded: 3 institutions, {len(student_ids) + len(river_students) + len(sun_students)} students, "
              f"{len(alumni_ids) + len(river_alumni_ids) + len(sun_alumni_ids)} alumni, "
              f"{len(opp_ids)} opportunities, "
              f"{len(student_ids) + len(river_students) + len(sun_students)} student profiles.")
        print("Demo accounts: superadmin@alumnimeet.ai / DemoPass123! (SUPER_ADMIN)")
        print("             admin@demoit.edu / DemoPass123! (INSTITUTION_ADMIN)")


if __name__ == "__main__":
    main()
