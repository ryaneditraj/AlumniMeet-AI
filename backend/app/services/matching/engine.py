"""Hybrid matching engine.

Pipeline (both directions):
  1. structured candidate retrieval (SQL filters + hard constraints)
  2. vector similarity (pgvector, when embeddings exist)
  3. graph relationship discovery (edge traversal)
  4. merge + dedupe
  5. weighted ranking (30/20/20/15/10/5) with hard-constraint override
  6. grounded explanation signals (+ LLM/local explanation)

Hard constraints ALWAYS win: opted-out, unavailable, private or
cross-institution candidates are removed before ranking — never after.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..ai.service import ExtractedIntent, ai_service

# Configurable weights (experiment-friendly)
WEIGHTS: dict[str, float] = {
    "expertise_relevance": 0.30,
    "capability_fit": 0.20,
    "willingness": 0.20,
    "goal_context": 0.15,
    "availability": 0.10,
    "relationship_access": 0.05,
}

CAPABILITY_FOR_NEED = {
    "mentorship": "mentor_students",
    "internship": "offer_internships",
    "internship_placement": "offer_internships",
    "funding_advice": "funding_guidance",
    "technical_guidance": "technical_guidance",
    "career_advice": "career_advice",
    "project_collaboration": "mentor_students",
    "research_collaboration": "technical_guidance",
    "manufacturing_help": "technical_guidance",
    "industry_introduction": "industry_introductions",
    "project_review": "review_projects",
    "startup_support": "support_startups",
}


@dataclass
class ScoredCandidate:
    user_id: str
    name: str
    role: str
    score: float
    breakdown: dict[str, float]
    signals: list[str] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)


def _clamp(x: float) -> float:
    return max(0.0, min(1.0, x))


@dataclass
class MatchRequest:
    direction: Literal["student_to_alumni", "alumni_to_student"]
    subject_id: str
    institution_id: str
    intent: ExtractedIntent
    raw_text: str = ""


class MatchingEngine:
    # ------------------------------------------------------------------ #
    def match(self, db: Session, req: MatchRequest, *, top_n: int = 10,
              user_id: str | None = None) -> list[ScoredCandidate]:
        if req.direction == "student_to_alumni":
            candidates = self._retrieve_alumni(db, req)
        else:
            candidates = self._retrieve_students(db, req)
        if not candidates:
            return []

        query_vec = ai_service.embed_query(db, req.raw_text) if req.raw_text else None
        graph_edges = self._graph_access(db, req)

        scored: list[ScoredCandidate] = []
        for cand in candidates:
            b, signals = self._score_one(db, req, cand, query_vec, graph_edges)
            total = sum(WEIGHTS[k] * b[k] for k in WEIGHTS)
            scored.append(
                ScoredCandidate(
                    user_id=cand["user_id"],
                    name=cand["name"],
                    role=cand["role"],
                    score=round(total, 4),
                    breakdown={k: round(b[k], 4) for k in b},
                    signals=signals,
                    meta={k: cand.get(k) for k in
                          ("org", "role_title", "skills", "can_provide", "department",
                           "graduation_year", "interests", "goals", "availability",
                           "industry", "program", "verified")},
                )
            )
        scored.sort(key=lambda c: -c.score)
        return scored[:top_n]

    # ------------------------------------------------------------------ #
    # Retrieval (structured filters = hard constraints applied here)
    # ------------------------------------------------------------------ #
    def _retrieve_alumni(self, db: Session, req: MatchRequest) -> list[dict[str, Any]]:
        intent = req.intent
        rows = db.execute(
            text(
                """
                SELECT u.id::text AS user_id, u.full_name AS name, u.role,
                       ap.current_org AS org, ap.role_title, ap.industry,
                       ap.department, ap.graduation_year, ap.skills, ap.can_provide,
                       ap.professional_interests AS interests, ap.mentorship_preferences,
                       ap.availability_status, ap.available_hours_week,
                       ap.accepts_students, ap.opt_out_categories, ap.verified,
                       ap.embedding::text AS embedding
                FROM alumni_profiles ap
                JOIN users u ON u.id = ap.user_id
                WHERE ap.institution_id = :inst
                  AND u.status = 'active'
                  AND u.role = 'ALUMNI'
                  AND ap.accepts_students = true
                  AND ap.availability_status <> 'unavailable'
                  AND u.visibility <> 'private'
                  AND ap.visibility <> 'private'
                """
            ),
            {"inst": req.institution_id},
        ).mappings().all()

        out = []
        for r in rows:
            row = dict(r)
            # Hard constraint: opt-out categories must never be overridden by
            # the ranking — candidates matching a domain the alumnus opted out
            # of are dropped entirely before scoring.
            opt_outs = [str(o).lower() for o in (row.get("opt_out_categories") or [])]
            domains = [d.lower() for d in intent.domains] + [k.lower() for k in intent.keywords]
            opted_out = False
            for o in opt_outs:
                if any(o and (o in dom or dom in o) for dom in domains):
                    opted_out = True
                    break
            if opted_out:
                continue
            row["availability"] = {
                "status": row["availability_status"],
                "hours_week": row["available_hours_week"],
            }
            row.pop("opt_out_categories", None)
            row.pop("mentorship_preferences", None)
            out.append(row)
        return out

    def _retrieve_students(self, db: Session, req: MatchRequest) -> list[dict[str, Any]]:
        """Alumni-to-student: find students whose needs/goals fit the offering."""
        intent = req.intent
        # The 'intent' here comes from the alumni's offering statement; skills they
        # can teach map onto students' skills_required/goals/domains.
        rows = db.execute(
            text(
                """
                SELECT u.id::text AS user_id, u.full_name AS name, u.role,
                       sp.department, sp.graduation_year, sp.program,
                       sp.interests, sp.goals, sp.building, sp.support_needs,
                       sp.embedding::text AS embedding
                FROM student_profiles sp
                JOIN users u ON u.id = sp.user_id
                WHERE sp.institution_id = :inst
                  AND u.status = 'active'
                  AND u.role = 'STUDENT'
                  AND u.visibility <> 'private'
                  AND sp.visibility <> 'private'
                """
            ),
            {"inst": req.institution_id},
        ).mappings().all()
        out = []
        for r in rows:
            row = dict(r)
            row["availability"] = {"status": "available"}
            out.append(row)
        return out

    # ------------------------------------------------------------------ #
    # Graph traversal — relationship accessibility
    # ------------------------------------------------------------------ #
    def _graph_access(self, db: Session, req: MatchRequest) -> dict[str, dict[str, Any]]:
        """2-hop relationship discovery around the subject. Returns
        candidate_id -> {hops, rel_types, via}."""
        rows = db.execute(
            text(
                """
                -- direct edges of the subject
                WITH direct AS (
                    SELECT CASE WHEN src_id = CAST(:subject AS uuid)
                                THEN dst_id ELSE src_id END AS other_id,
                           rel_type, 1 AS hop
                    FROM graph_edges
                    WHERE institution_id = :inst
                      AND (src_id = CAST(:subject AS uuid) OR dst_id = CAST(:subject AS uuid))
                      AND consent_status <> 'revoked'
                ),
                -- edges of those neighbours (2-hop)
                second AS (
                    SELECT DISTINCT
                        CASE WHEN e.src_id = d.other_id THEN e.dst_id ELSE e.src_id END
                            AS other_id,
                        e.rel_type, 2 AS hop
                    FROM graph_edges e
                    JOIN direct d ON (e.src_id = d.other_id OR e.dst_id = d.other_id)
                    WHERE e.institution_id = :inst
                      AND e.consent_status <> 'revoked'
                      AND e.rel_type <> 'MATCHED_WITH'
                )
                SELECT other_id::text, rel_type, hop FROM direct
                UNION ALL
                SELECT other_id::text, rel_type, hop FROM second
                """
            ),
            {"inst": req.institution_id, "subject": req.subject_id},
        ).fetchall()

        access: dict[str, dict[str, Any]] = {}
        for other_id, rel_type, hop in rows:
            if other_id == req.subject_id:
                continue
            entry = access.setdefault(other_id, {"hops": 3, "rel_types": set(), "via": []})
            entry["hops"] = min(entry["hops"], int(hop))
            entry["rel_types"].add(rel_type)
            if len(entry["via"]) < 3:
                entry["via"].append(f"{rel_type} (hop {hop})")
        return access

    # ------------------------------------------------------------------ #
    # Scoring
    # ------------------------------------------------------------------ #
    def _score_one(
        self,
        db: Session,
        req: MatchRequest,
        cand: dict[str, Any],
        query_vec: list[float] | None,
        graph_access: dict[str, dict[str, Any]],
    ) -> tuple[dict[str, float], list[str]]:
        intent = req.intent
        breakdown: dict[str, float] = {}
        signals: list[str] = []

        # ---- 1. Expertise relevance (30%) ---------------------------- #
        cand_skills = _names(cand.get("skills")) + _names(cand.get("interests"))
        if req.direction == "alumni_to_student":
            cand_skills = _names(cand.get("interests")) + _names(cand.get("goals")) \
                + _names(cand.get("support_needs"))
        wanted = [s.lower() for s in intent.skills_required] + \
                 [d.lower() for d in intent.domains] + \
                 [k.lower() for k in intent.keywords]
        overlap = _overlap(cand_skills, wanted)
        # semantic component: embedding similarity when both sides have vectors
        sem = 0.0
        if query_vec is not None and cand.get("embedding") is not None:
            sem = _cosine(query_vec, _as_vec(cand["embedding"]))
        expertise = _clamp(0.7 * overlap + 0.3 * sem)
        if overlap > 0:
            hits = _matched(cand_skills, wanted)[:4]
            signals.append("Overlapping expertise: " + ", ".join(hits))
        if sem >= 0.35:
            signals.append(f"Semantic similarity to your request ({sem:.0%})")
        breakdown["expertise_relevance"] = expertise

        # ---- 2. Capability fit (20%) --------------------------------- #
        needed_caps = {CAPABILITY_FOR_NEED[n] for n in intent.need_types
                       if n in CAPABILITY_FOR_NEED}
        have_caps = {str(c) for c in (cand.get("can_provide") or [])}
        if req.direction == "alumni_to_student":
            # capability fit = student's expressed needs match alumni offering
            need_text = " ".join(_names(cand.get("support_needs")) +
                                 _names(cand.get("goals"))).lower()
            have_caps = {str(c) for c in (intent.need_types or [])}
            needed_caps = {str(c) for c in (cand.get("can_provide") or [])} or \
                {CAPABILITY_FOR_NEED.get(n, n) for n in intent.need_types}
            fit = 1.0 if any(
                kw in need_text for cap in have_caps
                for kw in [cap.replace("_", " ")]
            ) else _overlap(list(have_caps), list(needed_caps))
            if fit > 0:
                signals.append("Your offering directly addresses their stated needs")
        else:
            fit = _overlap(list(have_caps), list(needed_caps)) if needed_caps else 0.5
            if needed_caps and fit > 0:
                signals.append(
                    "Can provide: " + ", ".join(sorted(needed_caps & have_caps))
                )
            elif not needed_caps:
                fit = 0.5
        breakdown["capability_fit"] = _clamp(fit)

        # ---- 3. Willingness (20%) ------------------------------------ #
        if req.direction == "student_to_alumni":
            accepts = bool(cand.get("accepts_students", True))
            caps_count = len(cand.get("can_provide") or [])
            prefs = cand.get("mentorship_preferences") or {}
            willing = 0.35 if not accepts else min(1.0, 0.55 + 0.15 * caps_count)
            if prefs:
                willing = min(1.0, willing + 0.2)
                signals.append("Active mentorship preferences stated")
            if accepts and caps_count:
                signals.append(f"Open to helping ({caps_count} capability types)")
        else:
            # willingness of student = explicit goals/support needs present
            goals = _names(cand.get("goals")) + _names(cand.get("support_needs"))
            willing = _clamp(0.4 + 0.15 * min(len(goals), 4))
            if goals:
                signals.append("Active goals: " + "; ".join(goals[:2]))
        breakdown["willingness"] = willing

        # ---- 4. Goal / context relevance (15%) ----------------------- #
        cand_text = " ".join(
            _names(cand.get("goals")) + _names(cand.get("interests")) +
            _names(cand.get("building")) + _names(cand.get("support_needs")) +
            _names(cand.get("professional_interests")) +
            [str(cand.get("department") or ""), str(cand.get("industry") or ""),
             str(cand.get("org") or ""), str(cand.get("role_title") or ""),
             str(cand.get("program") or "")]
        ).lower()
        goal_overlap = _overlap(cand_text.split(), [w for w in wanted if len(w) > 3])
        # also: need-type alignment for alumni-to-student
        ctx = _clamp(goal_overlap * 1.6)
        if ctx > 0.2:
            signals.append("Context aligned with your goals")
        breakdown["goal_context"] = ctx

        # ---- 5. Availability (10%) ----------------------------------- #
        avail = cand.get("availability") or {}
        status = avail.get("status", "available")
        hours = int(avail.get("hours_week") or 2) if isinstance(avail, dict) else 2
        av = {"available": 1.0, "limited": 0.55, "unavailable": 0.0}.get(status, 0.5)
        av = _clamp(av * (0.6 + min(hours, 6) / 10))
        if status == "unavailable":
            signals.append("Currently unavailable")  # won't happen post-filter, kept for clarity
        elif status == "limited":
            signals.append("Limited availability this term")
        else:
            signals.append(f"Available (~{hours}h/week)")
        breakdown["availability"] = av

        # ---- 6. Relationship accessibility (5%) ---------------------- #
        acc = graph_access.get(cand["user_id"])
        if acc:
            rel = 1.0 if acc["hops"] == 1 else (0.6 if acc["hops"] == 2 else 0.3)
            sample = sorted(acc["rel_types"])[:3]
            signals.append("Connected via: " + ", ".join(s.replace("_", " ").title() for s in sample))
        else:
            rel = 0.15  # cold path — still recommendable
        breakdown["relationship_access"] = rel

        return breakdown, signals


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _names(value: Any) -> list[str]:
    out: list[str] = []
    if isinstance(value, list):
        for item in value:
            if isinstance(item, str):
                out.append(item)
            elif isinstance(item, dict):
                out.append(str(item.get("name") or item.get("title") or ""))
            else:
                out.append(str(item))
    elif isinstance(value, str) and value:
        out.append(value)
    return [v for v in out if v]


def _overlap(candidate_terms: list[str], wanted_terms: list[str]) -> float:
    if not wanted_terms or not candidate_terms:
        return 0.0
    cand = {t.lower().strip() for t in candidate_terms if t}
    want = {w.lower().strip() for w in wanted_terms if w}
    if not cand or not want:
        return 0.0
    # substring-aware matching ("cv" matches "computer vision" token-wise)
    hits = 0
    for w in want:
        if w in cand or any(w in c or c in w for c in cand if len(c) > 2):
            hits += 1
    return _clamp(hits / max(len(want), 1))


def _matched(candidate_terms: list[str], wanted_terms: list[str]) -> list[str]:
    cand = {t.lower().strip(): t for t in candidate_terms if t}
    hits: list[str] = []
    for w in wanted_terms:
        for c_low, c_orig in cand.items():
            if w and (w in c_low or c_low in w) and c_orig not in hits:
                hits.append(c_orig)
                break
    return hits


def _as_vec(value: Any) -> list[float]:
    if isinstance(value, str):
        return [float(x) for x in value.strip("[]").split(",") if x]
    if isinstance(value, (list, tuple)):
        return [float(x) for x in value]
    return []


def _cosine(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a)) or 1.0
    nb = math.sqrt(sum(y * y for y in b)) or 1.0
    return max(0.0, dot / (na * nb))


matching_engine = MatchingEngine()
