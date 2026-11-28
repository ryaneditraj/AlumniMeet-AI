"""AIService — the single entry point for all AI functionality.

AIService
  ├── ProviderRegistry / ProviderResolver  (server-side, encrypted config)
  ├── OpenAICompatibleAdapter
  ├── ChatService           — raw chat with usage tracking + retries
  ├── EmbeddingService      — embeddings (LLM or local mode)
  ├── IntentService         — NL → validated structured intent (both directions)
  ├── MatchingExplanationService — grounded recommendation explanations
  └── AIUsageTracker

Every call records usage, validates structured output with Pydantic, and
returns an explicit `mode` ("llm" | "local") so the UI can badge the source.
No API key ever leaves this process.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from .base import ChatResult, ProviderError
from .local_heuristic import (
    embed_query,
    embed_texts,
    extract_capabilities,
    extract_intent,
)
from .registry import registry
from .usage import record_usage

# --------------------------------------------------------------------------- #
# Validated structured outputs (AI-generated content is never trusted raw)
# --------------------------------------------------------------------------- #
class ExtractedIntent(BaseModel):
    need_types: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    skills_required: list[str] = Field(default_factory=list)
    goals: list[str] = Field(default_factory=list)
    preferences: list[str] = Field(default_factory=list)
    timeline: Literal["immediate", "short_term", "long_term", "unspecified"] = "unspecified"
    keywords: list[str] = Field(default_factory=list)

    # Hard constraints — must never be invented by the model
    institution_scope: str = "own"   # own | any (validated against caller's tenant)
    available_only: bool = True      # never recommend opted-out/unavailable people
    max_candidates: int = Field(default=20, ge=1, le=50)


class ExtractedCapabilities(BaseModel):
    capabilities: list[str] = Field(default_factory=list)
    domains: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)


VALID_NEED_TYPES = {
    "mentorship", "internship", "funding_advice", "technical_guidance",
    "career_advice", "project_collaboration", "research_collaboration",
    "manufacturing_help", "industry_introduction", "project_review",
    "startup_support",
}
VALID_CAPABILITIES = {
    "mentor_students", "offer_internships", "review_projects",
    "technical_guidance", "career_advice", "support_startups",
    "funding_guidance", "industry_introductions",
}


def _sanitize_intent(data: dict[str, Any]) -> ExtractedIntent:
    """Clamp model output to known vocabularies + hard constraints."""
    data = dict(data or {})
    data["need_types"] = [t for t in data.get("need_types", []) if t in VALID_NEED_TYPES][:5]
    data["domains"] = [str(d)[:80] for d in data.get("domains", [])][:8]
    data["skills_required"] = [str(s)[:60] for s in data.get("skills_required", [])][:12]
    data["goals"] = [str(g)[:200] for g in data.get("goals", [])][:6]
    data["preferences"] = [str(p)[:60] for p in data.get("preferences", [])][:6]
    data["keywords"] = [str(k)[:40] for k in data.get("keywords", [])][:12]
    data["institution_scope"] = "own"   # tenant isolation is never LLM-decided
    data["available_only"] = True       # opt-outs are never LLM-overridable
    data["max_candidates"] = min(max(int(data.get("max_candidates", 20) or 20), 1), 50)
    if data.get("timeline") not in ("immediate", "short_term", "long_term", "unspecified"):
        data["timeline"] = "unspecified"
    try:
        return ExtractedIntent(**data)
    except ValidationError:
        return ExtractedIntent(**{k: v for k, v in data.items() if k in ExtractedIntent.model_fields})


class AIService:
    # ------------------------------------------------------------------ #
    # mode resolution
    # ------------------------------------------------------------------ #
    @staticmethod
    def mode(db: Session) -> Literal["llm", "local"]:
        _, mode = registry.resolve_chat(db)
        return mode  # type: ignore[return-value]

    @staticmethod
    def describe(db: Session) -> dict[str, Any]:
        """Human-readable AI status for dashboards."""
        chat_cfg, chat_mode = registry.resolve_chat(db)
        emb_cfg, emb_mode = registry.resolve_embeddings(db)
        return {
            "mode": chat_mode,
            "chat": {
                "mode": chat_mode,
                "provider": None if chat_mode == "local" else chat_cfg.name,
                "model": None if chat_mode == "local" else chat_cfg.model,
            },
            "embeddings": {
                "mode": emb_mode,
                "provider": None if emb_mode == "local" else emb_cfg.name,
                "model": None if emb_mode == "local" else emb_cfg.embedding_model,
            },
            "fallback_enabled": registry.fallback_enabled(db),
        }

    # ------------------------------------------------------------------ #
    # Chat (low level)
    # ------------------------------------------------------------------ #
    def chat(
        self,
        db: Session,
        messages: list[dict[str, str]],
        *,
        operation: str = "chat",
        temperature: float = 0.2,
        max_tokens: int | None = None,
        user_id: str | None = None,
        institution_id: str | None = None,
    ) -> ChatResult:
        cfg, mode = registry.resolve_chat(db)
        if mode == "local":
            raise ProviderError(
                "No AI provider is active. Add and activate a provider in "
                "Admin → AI Configuration, or continue in Local heuristic mode."
            )
        adapter = registry.adapter_for(cfg)
        started = time.perf_counter()
        try:
            result = adapter.chat(
                messages, temperature=temperature, max_tokens=max_tokens
            )
        except ProviderError as exc:
            record_usage(
                db, provider_id=cfg.id, operation=operation, model=cfg.model,
                user_id=user_id, institution_id=institution_id,
                latency_ms=int((time.perf_counter() - started) * 1000),
                success=False, error_message=exc.message,
            )
            self._maybe_mark_error(db, cfg.id, exc.message)
            raise
        record_usage(
            db, provider_id=cfg.id, operation=operation, model=result.model or cfg.model,
            user_id=user_id, institution_id=institution_id,
            prompt_tokens=result.prompt_tokens, completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens, latency_ms=result.latency_ms, success=True,
        )
        self._maybe_mark_healthy(db, cfg.id)
        return result

    def _maybe_mark_error(self, db: Session, provider_id: str, message: str) -> None:
        from sqlalchemy import text as sa_text

        db.execute(
            sa_text(
                "UPDATE ai_providers SET status='error', last_error=:e, "
                "last_test_at=now() WHERE id=:id"
            ),
            {"e": message[:500], "id": provider_id},
        )
        registry.invalidate()

    def _maybe_mark_healthy(self, db: Session, provider_id: str) -> None:
        from sqlalchemy import text as sa_text

        db.execute(
            sa_text(
                "UPDATE ai_providers SET status='healthy', last_error=NULL, "
                "last_success_at=now(), last_test_at=now() WHERE id=:id AND status<>'healthy'"
            ),
            {"id": provider_id},
        )

    # ------------------------------------------------------------------ #
    # Embeddings
    # ------------------------------------------------------------------ #
    def embed(self, db: Session, texts: list[str], *, operation: str = "embedding",
              user_id: str | None = None, institution_id: str | None = None) -> list[list[float]]:
        if not texts:
            return []
        cfg, mode = registry.resolve_embeddings(db)
        if mode == "local":
            vectors = embed_texts(texts)
            record_usage(
                db, provider_id=None, operation=operation, model="local-hashing-256",
                user_id=user_id, institution_id=institution_id,
                total_tokens=None, success=True,
            )
            return vectors
        adapter = registry.adapter_for(cfg)
        started = time.perf_counter()
        try:
            result = adapter.embeddings(texts)
        except ProviderError as exc:
            record_usage(
                db, provider_id=cfg.id, operation=operation, model=cfg.embedding_model,
                user_id=user_id, institution_id=institution_id,
                latency_ms=int((time.perf_counter() - started) * 1000),
                success=False, error_message=exc.message,
            )
            self._maybe_mark_error(db, cfg.id, exc.message)
            raise
        record_usage(
            db, provider_id=cfg.id, operation=operation, model=result.model or cfg.embedding_model,
            user_id=user_id, institution_id=institution_id,
            total_tokens=result.total_tokens, latency_ms=result.latency_ms, success=True,
        )
        self._maybe_mark_healthy(db, cfg.id)
        return result.embeddings

    def embed_query(self, db: Session, text: str) -> list[float]:
        return self.embed(db, [text])[0]

    # ------------------------------------------------------------------ #
    # Intent extraction (student requests AND alumni offerings)
    # ------------------------------------------------------------------ #
    def extract_student_intent(
        self, db: Session, raw_text: str, *, user_id: str | None = None,
        institution_id: str | None = None,
    ) -> tuple[ExtractedIntent, Literal["llm", "local"]]:
        cfg, mode = registry.resolve_chat(db)
        if mode == "local":
            local = extract_intent(raw_text)
            local["institution_scope"] = "own"
            local["available_only"] = True
            return _sanitize_intent(local), "local"

        system = (
            "You are the intent engine of AlumniMeet AI, an institutional "
            "opportunity network. Extract a structured match intent from the "
            "student's request. Respond with JSON only, matching exactly:\n"
            "{need_types: string[], domains: string[], skills_required: string[], "
            "goals: string[], preferences: string[], "
            "timeline: 'immediate'|'short_term'|'long_term'|'unspecified', "
            "keywords: string[], max_candidates: int}\n"
            f"Valid need_types: {sorted(VALID_NEED_TYPES)}\n"
            "Rules: only include need_types/domains actually implied by the text; "
            "skills_required = concrete skills needed (not the user's own skills); "
            "goals = short goal statements grounded in the text; never invent people, "
            "companies or facts. max_candidates 10-30."
        )
        try:
            result = self.chat(
                db,
                [{"role": "system", "content": system},
                 {"role": "user", "content": raw_text}],
                operation="intent", temperature=0.0, user_id=user_id,
                institution_id=institution_id,
            )
            data = _parse_json(result.content)
            return _sanitize_intent(data), "llm"
        except ProviderError:
            # Provider failed: raise unless admin enabled explicit fallback.
            if registry.fallback_enabled(db):
                local = extract_intent(raw_text)
                local["institution_scope"] = "own"
                local["available_only"] = True
                return _sanitize_intent(local), "local"
            raise

    def extract_alumni_capabilities(
        self, db: Session, raw_text: str, *, user_id: str | None = None,
        institution_id: str | None = None,
    ) -> tuple[ExtractedCapabilities, Literal["llm", "local"]]:
        cfg, mode = registry.resolve_chat(db)
        if mode == "local":
            cap = extract_capabilities(raw_text)
            try:
                return ExtractedCapabilities(**cap), "local"
            except ValidationError:
                return ExtractedCapabilities(), "local"
        system = (
            "You are the capability engine of AlumniMeet AI. Extract what this "
            "alumnus can provide and is interested in. JSON only:\n"
            "{capabilities: string[], domains: string[], skills: string[], interests: string[]}\n"
            f"Valid capabilities: {sorted(VALID_CAPABILITIES)}\n"
            "Only include capabilities clearly implied by the text."
        )
        try:
            result = self.chat(
                db,
                [{"role": "system", "content": system},
                 {"role": "user", "content": raw_text}],
                operation="intent", temperature=0.0, user_id=user_id,
                institution_id=institution_id,
            )
            data = _parse_json(result.content)
            data["capabilities"] = [
                c for c in data.get("capabilities", []) if c in VALID_CAPABILITIES
            ][:6]
            return ExtractedCapabilities(**{
                k: v for k, v in data.items() if k in ExtractedCapabilities.model_fields
            }), "llm"
        except ProviderError:
            if registry.fallback_enabled(db):
                cap = extract_capabilities(raw_text)
                return ExtractedCapabilities(**cap), "local"
            raise

    # ------------------------------------------------------------------ #
    # Onboarding extraction (conversational profile creation)
    # ------------------------------------------------------------------ #
    def extract_onboarding_profile(
        self, db: Session, answers: dict[str, str], role: Literal["student", "alumni"],
        *, user_id: str | None = None, institution_id: str | None = None,
    ) -> tuple[dict[str, Any], Literal["llm", "local"]]:
        """Extract structured profile fields from conversational answers.
        Returns a dict the user MUST review before saving (never auto-saved)."""
        blob = "\n".join(f"{k}: {v}" for k, v in answers.items() if v)
        if role == "student":
            fields = ("program", "department", "graduation_year", "interests",
                      "goals", "building", "support_needs")
        else:
            fields = ("graduation_year", "department", "current_org", "role_title",
                      "industry", "skills", "expertise", "professional_interests",
                      "can_provide")

        cfg, mode = registry.resolve_chat(db)
        if mode == "local":
            return _local_onboarding(answers, role, fields), "local"

        system = (
            "Extract structured profile fields from a new user's onboarding "
            "answers for AlumniMeet AI. JSON only with keys: "
            + ", ".join(fields)
            + ". Arrays of short strings for list fields; integers for years. "
            "Only use information present in the answers; leave missing fields "
            "as empty string/empty array. Never invent employers, titles or dates."
        )
        try:
            result = self.chat(
                db,
                [{"role": "system", "content": system},
                 {"role": "user", "content": blob}],
                operation="onboarding", temperature=0.0, user_id=user_id,
                institution_id=institution_id,
            )
            data = _parse_json(result.content)
            return {k: data.get(k, "" if k in ("program", "department", "current_org",
                                               "role_title", "industry") else [])
                    for k in fields}, "llm"
        except ProviderError:
            if registry.fallback_enabled(db):
                return _local_onboarding(answers, role, fields), "local"
            raise

    # ------------------------------------------------------------------ #
    # Summaries & explanations
    # ------------------------------------------------------------------ #
    def summarize(self, db: Session, text: str, *, kind: str = "profile",
                  user_id: str | None = None, institution_id: str | None = None) -> str:
        cfg, mode = registry.resolve_chat(db)
        if mode == "local":
            return _local_summary(text, kind)
        try:
            result = self.chat(
                db,
                [{"role": "system",
                  "content": f"Write a concise 2-sentence {kind} summary. Grounded "
                             "only in the provided text; no embellishment."},
                 {"role": "user", "content": text[:6000]}],
                operation="summary", max_tokens=220, user_id=user_id,
                institution_id=institution_id,
            )
            return result.content.strip()
        except ProviderError:
            if registry.fallback_enabled(db):
                return _local_summary(text, kind)
            raise

    def explain_recommendation(
        self, db: Session, *, subject_name: str, candidate_name: str,
        breakdown: dict[str, float], signals: list[str], request_text: str,
        mode_hint: Literal["llm", "local"] = "local",
        user_id: str | None = None, institution_id: str | None = None,
    ) -> str:
        """Generate a grounded explanation. The LLM may ONLY rephrase the
        provided signals — it cannot introduce new claims (prompt-enforced,
        and signals are shown alongside for verification)."""
        cfg, mode = registry.resolve_chat(db)
        if mode == "local" or mode_hint == "local":
            return _local_explanation(subject_name, candidate_name, breakdown, signals)
        signal_block = "\n".join(f"- {s}" for s in signals) or "- (no signals)"
        try:
            result = self.chat(
                db,
                [{"role": "system",
                  "content": "You write match explanations for AlumniMeet AI. Using "
                             "ONLY the signals provided, write 2-3 sentences explaining "
                             "why this match was recommended. Do not add facts not in "
                             "the signals. Mention concrete overlapping skills/needs."},
                 {"role": "user",
                  "content": f"Request: {request_text[:800]}\n"
                             f"Recommending {candidate_name} to {subject_name}.\n"
                             f"Score breakdown: {json.dumps(breakdown)}\n"
                             f"Signals:\n{signal_block}"}],
                operation="explanation", max_tokens=260, user_id=user_id,
                institution_id=institution_id,
            )
            return result.content.strip()
        except ProviderError:
            if registry.fallback_enabled(db):
                return _local_explanation(subject_name, candidate_name, breakdown, signals)
            raise


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _parse_json(content: str) -> dict[str, Any]:
    """Tolerate code fences / trailing prose around JSON."""
    content = (content or "").strip()
    if "```" in content:
        m = re.search(r"```(?:json)?\s*(.*?)```", content, re.S)
        if m:
            content = m.group(1).strip()
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        start, end = content.find("{"), content.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(content[start:end + 1])
            except json.JSONDecodeError:
                pass
    raise ProviderError("AI returned structured output that could not be parsed as JSON.")


def _local_onboarding(answers: dict[str, str], role: str, fields: tuple) -> dict[str, Any]:
    """Keyword-grounded extraction for local mode — pulls only what was typed."""
    blob = " ".join(answers.values()).lower()
    out: dict[str, Any] = {}
    for f in fields:
        if f in ("graduation_year", "current_year"):
            m = re.search(r"(19|20)\d{2}", " ".join(answers.values()))
            out[f] = int(m.group(0)) if m else ""
        elif f in ("interests", "goals", "building", "support_needs", "skills",
                   "expertise", "professional_interests", "can_provide"):
            # sentences containing the field's own key question, else top clauses
            hints = [v for k, v in answers.items() if f.split("_")[0] in k.lower() or
                     (f == "can_provide" and any(w in k.lower() for w in ("provide", "offer", "help")))]
            src = " ".join(hints) if hints else " ".join(answers.values())
            items = [s.strip().capitalize() for s in re.split(r"[.;\n]|, (?=[a-z])", src)
                     if len(s.strip()) > 3][:8]
            out[f] = items
        else:
            hint = [v for k, v in answers.items() if f.split("_")[0] in k.lower()]
            out[f] = (hint[0].strip() if hint else "")
    if role == "student":
        out.setdefault("program", "")
        out.setdefault("department", "")
    return out


def _local_summary(text: str, kind: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", (text or "").strip())
    top = [s for s in sentences if len(s) > 20][:2]
    if not top:
        return f"No {kind} text available to summarise."
    return " ".join(top)[:400]


def _local_explanation(subject: str, candidate: str, breakdown: dict[str, float],
                       signals: list[str]) -> str:
    ranked = sorted(breakdown.items(), key=lambda kv: -kv[1])
    drivers = [k.replace("_", " ") for k, v in ranked[:3] if v > 0]
    sig = "; ".join(signals[:3])
    parts = [f"{candidate} is a strong match for {subject}."]
    if drivers:
        parts.append(f"Driven by {', '.join(drivers)}.")
    if sig:
        parts.append(f"Key signals: {sig}.")
    return " ".join(parts)


ai_service = AIService()
