"""Network Assembly Engine — the signature feature.

Given a multi-requirement request, assembles the smallest practical set of
people that covers the requirements, using greedy weighted set-cover:

    marginal_gain(member) =
        Σ over uncovered requirements  (coverage(r, member) × slot_priority(r))
        × relevance(member) × willingness(member) × availability(member)

then trims members whose removal keeps coverage within tolerance (redundancy
pass). Fully transparent: every member carries role + rationale grounded in
real profile data. Never contacts anyone — student confirms, alumni consent.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from ..ai.service import ExtractedIntent, ai_service
from ..matching.engine import WEIGHTS, MatchingEngine, MatchRequest, ScoredCandidate, _clamp, _names, _overlap

# Map need_type → slot label used in the network
SLOT_LABELS = {
    "mentorship": "Mentorship",
    "technical_guidance": "Technical guidance",
    "funding_advice": "Funding advice",
    "manufacturing_help": "Manufacturing guidance",
    "industry_introduction": "Industry connections",
    "career_advice": "Career advice",
    "internship": "Internship opportunity",
    "startup_support": "Startup support",
    "project_review": "Project review",
    "research_collaboration": "Research collaboration",
    "project_collaboration": "Project collaboration",
}

PRIORITY = {  # slot priority when trimming redundancy
    "funding_advice": 1.0,
    "manufacturing_help": 1.0,
    "technical_guidance": 0.95,
    "mentorship": 0.9,
    "startup_support": 0.9,
    "industry_introduction": 0.85,
    "internship": 0.8,
    "research_collaboration": 0.8,
    "project_collaboration": 0.75,
    "project_review": 0.7,
    "career_advice": 0.6,
}


@dataclass
class NetworkMember:
    user_id: str
    name: str
    role: str
    rationale: str
    contribution: str
    score: float
    covered_slots: list[str] = field(default_factory=list)


@dataclass
class AssembledNetwork:
    title: str
    summary: str
    requirements: list[dict[str, Any]]
    members: list[NetworkMember]
    coverage_pct: float
    mode: str  # "llm" | "local"

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "summary": self.summary,
            "requirements": self.requirements,
            "members": [m.__dict__ for m in self.members],
            "coverage_pct": self.coverage_pct,
            "mode": self.mode,
        }


class NetworkAssemblyEngine:
    def __init__(self) -> None:
        self.matching = MatchingEngine()

    # ------------------------------------------------------------------ #
    def assemble(
        self,
        db: Session,
        *,
        subject_id: str,
        institution_id: str,
        intent: ExtractedIntent,
        raw_text: str,
        max_members: int = 6,
    ) -> AssembledNetwork:
        # 1. Slots to cover: one per need-type + top domains not already
        #    subsumed by a need slot (e.g. "funding" ⊂ "Funding advice").
        slots: list[str] = []
        for nt in intent.need_types:
            label = SLOT_LABELS.get(nt, nt.replace("_", " ").title())
            if label not in slots:
                slots.append(label)
        for d in intent.domains[:6]:
            if any(d.lower() in s.lower() for s in slots):
                continue  # already represented by a need slot
            label = f"{d.title()} domain expertise"
            if label not in slots:
                slots.append(label)
        if not slots:
            slots = ["General mentorship"]

        # 2. Candidate pool (larger than final network)
        pool = self.matching.match(
            db,
            MatchRequest(
                direction="student_to_alumni",
                subject_id=subject_id,
                institution_id=institution_id,
                intent=intent,
                raw_text=raw_text,
            ),
            top_n=30,
        )

        requirements = [
            {
                "slot": s,
                "priority": PRIORITY.get(NetworkAssemblyEngine._slot_key(s), 0.75),
                "covered_by": [],
            }
            for s in slots
        ]

        if not pool:
            return AssembledNetwork(
                title="Support network (no candidates found)",
                summary=(
                    "No available alumni matched the requirements — try broadening "
                    "the request or check that profiles are complete."
                ),
                requirements=requirements,
                members=[],
                coverage_pct=0.0,
                mode=ai_service.mode(db),
            )

        # 3. Coverage matrix: which slots can each candidate cover?
        coverage: dict[str, set[int]] = {}
        for cand in pool:
            covered = self._cover_slots(cand, requirements, intent)
            coverage[cand.user_id] = covered

        # 4. Greedy set-cover
        uncovered = set(range(len(requirements)))
        chosen: list[ScoredCandidate] = []
        while uncovered and len(chosen) < max_members:
            best, best_gain = None, 0.0
            for cand in pool:
                if cand.user_id in {c.user_id for c in chosen}:
                    continue
                gain = 0.0
                for idx in coverage[cand.user_id] & uncovered:
                    gain += requirements[idx]["priority"] * (0.4 + 0.6 * cand.score)
                # marginal bonus: complementarity — prefer members covering slots
                # nobody chosen so far can cover
                if gain <= 0:
                    continue
                # willingness/availability already inside cand.score; small
                # penalty for members who overlap heavily with chosen
                overlap_slots: set[int] = set()
                for prev in chosen:
                    overlap_slots |= coverage[prev.user_id]
                novelty = len((coverage[cand.user_id] & uncovered) - overlap_slots)
                gain *= 1.0 + 0.15 * novelty
                if gain > best_gain:
                    best, best_gain = cand, gain
            if best is None:
                break
            chosen.append(best)
            newly = coverage[best.user_id] & uncovered
            for idx in newly:
                requirements[idx]["covered_by"].append(best.user_id)
            uncovered -= newly

        # 5. Redundancy trim: drop members whose slots stay covered without them
        #    (weakest first = reverse greedy order)
        final: list[ScoredCandidate] = list(chosen)
        for cand in reversed(chosen):
            if len(final) <= 1:
                break
            others: set[int] = set()
            for prev in final:
                if prev.user_id != cand.user_id:
                    others |= coverage[prev.user_id]
            if coverage[cand.user_id] <= others:
                final.remove(cand)
        # preserve greedy order (best first)
        order = {c.user_id: i for i, c in enumerate(chosen)}
        final.sort(key=lambda c: order.get(c.user_id, 99))

        # refresh coverage after trim
        for req in requirements:
            req["covered_by"] = [u for u in req["covered_by"]
                                 if u in {c.user_id for c in final}]
        covered_slots = sum(1 for r in requirements if r["covered_by"])
        coverage_pct = round(100.0 * covered_slots / max(len(requirements), 1), 1)

        # 6. Members with roles + rationales grounded in signals
        members: list[NetworkMember] = []
        for cand in final:
            covered = [requirements[i]["slot"] for i in sorted(coverage[cand.user_id])
                       if i < len(requirements)]
            role = covered[0] if covered else "Advisor"
            rationale = self._rationale(cand, covered, intent)
            contribution = self._contribution(cand, covered)
            members.append(
                NetworkMember(
                    user_id=cand.user_id,
                    name=cand.name,
                    role=role,
                    rationale=rationale,
                    contribution=contribution,
                    score=cand.score,
                    covered_slots=covered,
                )
            )

        title = self._title(intent, raw_text)
        summary = (
            f"Assembled {len(members)} complementary member(s) covering "
            f"{covered_slots}/{len(requirements)} requirement slots "
            f"({coverage_pct}%). Selected by weighted set-cover over verified "
            f"profile signals — no one has been contacted yet."
        )
        mode = ai_service.mode(db)
        if mode == "llm":
            summary = self._llm_summary(db, intent, members, summary)

        return AssembledNetwork(
            title=title,
            summary=summary,
            requirements=requirements,
            members=members,
            coverage_pct=coverage_pct,
            mode=mode,
        )

    # ------------------------------------------------------------------ #
    @staticmethod
    def _slot_key(label: str) -> str:
        for k, v in SLOT_LABELS.items():
            if v == label:
                return k
        return label.lower().replace(" ", "_")

    @staticmethod
    def _cover_slots(cand: ScoredCandidate, requirements: list[dict],
                     intent: ExtractedIntent) -> set[int]:
        """Strict slot fit: a member covers a slot only with concrete evidence —
        an exact capability slug, or a whole-term match of the slot's core
        phrase against their skills/expertise/interests/org/role. Loose
        token overlap does NOT count (prevents one generalist claiming all)."""
        covered: set[int] = set()
        caps = {str(c) for c in (cand.meta.get("can_provide") or [])}
        # profile terms as a list of phrases (not one big blob)
        phrases: list[str] = []
        for field_name in ("skills", "expertise", "interests", "org",
                           "role_title", "industry", "department"):
            for n in _names(cand.meta.get(field_name)):
                phrases.append(n.lower())
        blob = " | ".join(phrases)

        for i, req in enumerate(requirements):
            slot = req["slot"]
            key = NetworkAssemblyEngine._slot_key(slot)
            # capability slots: exact capability match only
            cap = _CAP_FOR_SLOT.get(key)
            if cap and cap in caps:
                covered.add(i)
                continue
            # core phrase: strip generic suffixes
            core = slot.lower()
            for suffix in (" domain expertise", " advice", " guidance", " mentorship"):
                if core.endswith(suffix):
                    core = core[: -len(suffix)]
            core = core.strip()
            if not core:
                continue
            # whole-phrase match against any profile phrase
            if any(core in p for p in phrases):
                covered.add(i)
                continue
            # multi-word core: every significant word must appear in some phrase
            words = [w for w in core.split() if len(w) > 3]
            if words and all(any(w in p for p in phrases) for w in words):
                covered.add(i)
        return covered

    @staticmethod
    def _rationale(cand: ScoredCandidate, covered: list[str], intent: ExtractedIntent) -> str:
        parts: list[str] = []
        if covered:
            parts.append(f"Selected for {', '.join(covered).lower()}")
        top_signals = [s for s in cand.signals if s.startswith(("Overlapping", "Can provide",
                                                               "Semantic", "Context"))][:2]
        if top_signals:
            parts.append("; ".join(top_signals))
        org = cand.meta.get("org")
        role_title = cand.meta.get("role_title")
        if org and role_title:
            parts.append(f"{role_title} at {org}")
        elif org:
            parts.append(f"Works at {org}")
        elif role_title:
            parts.append(str(role_title))
        if not parts:
            parts.append("Strong profile alignment with the request")
        return ". ".join(parts) + "."

    @staticmethod
    def _contribution(cand: ScoredCandidate, covered: list[str]) -> str:
        if not covered:
            return "Advisory support as needed."
        return f"Will contribute via: {', '.join(covered).lower()}."

    @staticmethod
    def _title(intent: ExtractedIntent, raw_text: str) -> str:
        domains = ", ".join(d.title() for d in intent.domains[:2])
        if domains:
            return f"Support network — {domains}"
        if raw_text:
            return "Support network — " + raw_text.strip()[:60].rstrip(",.;") + "…"
        return "Support network"

    def _llm_summary(self, db: Session, intent: ExtractedIntent,
                     members: list[NetworkMember], fallback: str) -> str:
        roster = "\n".join(
            f"- {m.name}: {m.role} ({', '.join(m.covered_slots)})" for m in members
        )
        try:
            result = ai_service.chat(
                db,
                [{"role": "system",
                  "content": "Write one sentence (max 45 words) summarising why this "
                             "support network is well balanced. Use only the facts given."},
                 {"role": "user",
                  "content": f"Request needs: {', '.join(intent.need_types)}\n{roster}"}],
                operation="network_summary", max_tokens=140,
            )
            return result.content.strip()
        except Exception:
            return fallback


_CAP_FOR_SLOT = {
    "mentorship": "mentor_students",
    "technical_guidance": "technical_guidance",
    "funding_advice": "funding_guidance",
    "industry_introduction": "industry_introductions",
    "career_advice": "career_advice",
    "startup_support": "support_startups",
    "internship": "offer_internships",
    "project_review": "review_projects",
}


network_assembly_engine = NetworkAssemblyEngine()
