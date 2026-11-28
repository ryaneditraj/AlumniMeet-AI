# AlumniMeet AI — Implementation Plan

## 1. Environment findings & infrastructure decisions

| Requirement | Finding | Decision |
|---|---|---|
| PostgreSQL + pgvector | apt repos unreachable (network allowlist: github/npm/pypi only); no Docker | **PyPI `pgserver`** ships a self-contained PostgreSQL 16.2 with pgvector 0.6.2 — used for dev/test. Production README documents standard PostgreSQL. |
| Supabase Auth | No Supabase project/credentials available | **Functional alternative:** self-hosted JWT auth (access+refresh, PBKDF2 password hashing) behind a pluggable `AuthProvider` interface; README documents how to swap in Supabase Auth. |
| Supabase Storage | No Supabase project/credentials | **Functional alternative:** local disk storage service with the same interface (CV uploads, opportunity attachments). |
| AI provider | No real API keys available | Centralized OpenAI-compatible provider system, fully functional when admin supplies credentials. When **no provider is active**, the app runs in clearly-badged **Local heuristic mode** (deterministic intent extraction + feature-hashing embeddings) so every flow works end-to-end offline. No silent provider fallback — errors surface when a provider is configured and fails. |
| LLM from browser | n/a | All AI calls server-side only; keys encrypted at rest (Fernet), masked in API responses. |

## 2. Architecture

```
AlumniMeet-AI/
├── docs/PLAN.md                 # this file
├── backend/                     # FastAPI + SQLAlchemy + Pydantic
│   ├── app/
│   │   ├── main.py              # app factory, routers, middleware
│   │   ├── core/                # config, db, security, rbac, errors, rate_limit, audit
│   │   ├── services/ai/         # ProviderRegistry, OpenAICompatibleAdapter, ChatService,
│   │   │                        # EmbeddingService, IntentService, ExplanationService,
│   │   │                        # UsageTracker, LocalHeuristicMode
│   │   ├── services/            # matching, network_assembly, graph, embeddings_index
│   │   └── modules/             # auth users institutions students alumni profiles
│   │                            # opportunities graph ai matching network_assembly
│   │                            # introductions collaborations analytics admin
│   ├── migrations/              # versioned SQL migrations + runner
│   ├── seed/                    # fictional demo data (100 students, 50 alumni…)
│   └── tests/                   # pytest suite
└── frontend/                    # Next.js (App Router) + TypeScript + Tailwind
    └── src/app/                 # landing, auth, onboarding, /student, /alumni,
                                 # /graph, /opportunities, /admin (11 sections)
```

### Request flow
Browser → Next.js (UI, no AI calls) → `/api/*` rewrite → FastAPI (RBAC + tenant isolation) →
module service → **AIService** (ProviderResolver → active provider from encrypted config) → PostgreSQL.

### Matching pipeline (both directions)
1. Intent extraction (LLM when provider active, else local heuristic — mode always surfaced to user)
2. Structured validation (Pydantic hard constraints)
3. Candidate retrieval: structured SQL filters + pgvector similarity + graph-edge traversal
4. Merge/dedupe → hard-constraint filter (opt-outs, availability, visibility) → weighted rank
   (30 expertise / 20 capability / 20 willingness / 15 goal / 10 availability / 5 relationship)
5. Grounded explanation generation (LLM or template fallback citing real signals)
6. Persisted as `recommendations` for analytics

### Network assembly
Greedy weighted set-cover over requirement slots: maximize uncovered requirement weight ×
candidate relevance × willingness × availability, then trim redundant members. Transparent,
deterministic, testable. Roles + selection rationale returned per member. No auto-contact.

## 3. Security posture
- API keys: Fernet-encrypted at rest, never returned by any endpoint, masked (`sk-…abcd`) in UI
- RBAC enforced in FastAPI dependencies (not route hiding); institution scoping on every query
- Consent-gated introductions; contact info shared only post-acceptance
- Audit log for all admin mutations; rate limiting on auth + AI endpoints
- AI structured outputs validated with Pydantic; uploaded text treated as untrusted

## 4. Build order (incremental)
1. ✅ Environment probe, plan
2. Backend foundation: config, db, migrations, auth, RBAC, audit, rate limits
3. AI provider configuration system (models, encryption, registry, adapter, usage, admin API)
4. Domain modules: profiles (student/alumni), opportunities, graph edges, opt-outs, availability
5. Intelligence: intent, embeddings, matching engine, network assembly, explanations
6. Workflows: introductions → collaborations → outcomes; proactive discovery triggers
7. Analytics + admin APIs
8. Seed data with the two required demo scenarios
9. Frontend: design system → landing → auth/onboarding → student → alumni → graph → admin
10. Tests (auth, RBAC, tenant isolation, key masking, provider switching, intent, ranking,
    set-cover, intro permissions, opt-outs, outcomes) + README

## 5. Definition-of-done mapping
| DoD item | Where |
|---|---|
| Register/login, profiles CRUD | `modules/auth`, `modules/profiles`, `/register`, `/onboarding` |
| Admin configures OpenAI-compatible provider incl. Hack Club | `modules/ai` + Admin → AI Configuration |
| Switch providers without code change | ProviderResolver reads active provider per request |
| NL request interpretation both directions | IntentService + `/assistant`, alumni “find students” |
| Explainable recommendations | RecommendationExplanation per candidate |
| Support network assembly | NetworkAssemblyEngine + UI card |
| Real knowledge graph | `graph_edges` tables → React Flow explorer |
| Consent-based intros + outcomes | introductions/collaborations/outcomes modules |
| End-to-end demo | seed + demo walkthrough doc |

## 6. Known blockers / honest limitations
- No real AI credentials in this environment → Local heuristic mode (badged in UI); admin adds a provider to enable LLM quality.
- No Supabase credentials → self-hosted auth/storage with swap-in notes.
- Provider-side billing data is never invented; only app-side usage (tokens when returned, latency, errors) is shown.
