# AlumniMeet AI

An AI-native institutional opportunity network: students state what they need in
natural language, the platform interprets the intent, ranks real alumni on
deterministic weighted signals, assembles complementary support networks with a
set-cover algorithm, and routes consent-based introductions toward
collaborations and verified outcomes.

AI only ever **interprets and explains** — permissions, constraints, ranking and
set-cover are deterministic server-side code. AI never invents member data and
never bypasses authorization.

## Features (Definition of Done)

| Area | What ships |
| --- | --- |
| Registration & profiles | Students, alumni, institution admins; structured profiles with skills, goals, support needs, availability, opt-outs |
| AI provider configuration | Super-admin UI/API for any OpenAI-compatible endpoint (base URL, key, model, purpose). Test / activate / switch without code changes. Keys encrypted at rest (Fernet), masked in every response, never logged |
| NL intent interpretation | Both directions: student→alumni needs and alumni→student offerings; structured, sanitized intent the student confirms before matching |
| Explainable recommendations | 6-factor weighted ranking (30/20/20/15/10/5) with per-factor breakdown, signals and a grounded explanation |
| Support-network assembly | Greedy weighted set-cover over complementary slot coverage (e.g. agri-drone student → funding + manufacturing + vision mentors), with rationale and contribution per member |
| Relationship knowledge graph | React Flow graph over real edges only (matched-with, intro, collaboration) — no decorative edges |
| Consent-based introductions | Target-only respond; contact info shared **only after accept**; collaborations → outcomes; admin verification |
| Admin console | 11 sections incl. AI Configuration and AI Usage (per-model rollups) |
| Demo mode | Large seeded showcase: 3 institutions, 320 students, 180 alumni, 20 opportunities, 4,100+ graph edges, live intro lifecycle, 120 recommendations — see [Demo mode](#demo-mode) |

## Architecture

- **Backend** — FastAPI + PostgreSQL 16 (pgvector) + SQLAlchemy. Runs embedded
  via `pgserver` by default (zero external services) or against any Postgres via
  `DATABASE_URL`. Migrations apply automatically on startup.
- **Frontend** — Next.js (App Router, TypeScript, Tailwind, React Flow). The
  dev server rewrites `/api/*` to the backend; the browser never talks to AI
  providers directly.
- **AI** — pluggable provider registry: an activated OpenAI-compatible provider
  or a deterministic local heuristic fallback (explicitly reported as
  `mode: "llm" | "local"` on every response). **No silent fallback**: an
  activated-but-unreachable provider returns `502 provider_error`.

## Quick start

```bash
# 1. Backend (port 8000) — installs nothing system-wide
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd backend
../.venv/bin/python -m seed.seed          # demo dataset (see below)
../.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000

# 2. Frontend (port 3000)
cd frontend && npm install && npm run dev

# 3. Optional: enrich the demo with live API activity (networks,
#    recommendations, full intro lifecycle, outcomes, notifications)
../.venv/bin/python -m seed.demo_flow
```

Open http://localhost:3000 — API health: http://localhost:8000/api/health

### Demo accounts (seed, password `DemoPass123!`)

| Role | Email |
| --- | --- |
| Super admin | `superadmin@alumnimeet.ai` |
| Institution admin | `admin@demoit.edu` |
| Student (agri-drone scenario) | `aarav.drone@students.demoit.edu` |
| Alumni (funding match) | `farhan.sheikh@alumni.demoit.edu` |
| Student (security scenario) | `diya.security@students.demoit.edu` |
| Alumni | `vikram.rao@alumni.demoit.edu`, `meera.iyer@alumni.demoit.edu` |

All seeded people/opportunities are **fictional**.

## Demo mode

The seeder provisions a showcase-grade dataset that exercises every subsystem
with real rows (no fixtures, no mocked counts):

| Surface | What's in the demo DB |
| --- | --- |
| Tenancy | 3 institutions (`demoit`, `riverdale`, `sunrise`), scoped admins |
| People | 320 students + 180 alumni with profiles, skills, expertise, needs |
| Matching | 120 scored recommendations with per-factor breakdowns |
| Support networks | 12 assembled networks (set-cover), incl. 100%-coverage flagship |
| Knowledge graph | 4,100+ edges (HAS_SKILL, NEEDS, KNOWS, MENTORED, MATCHED_WITH…) |
| Introductions | Full lifecycle across all 5 statuses + contact-consent gating |
| Outcomes | Recorded outcomes incl. admin-verified, progress patches |
| Opportunities | 20 across mentorship/internship/funding/collab/event types |
| Notifications | 40+ real events from the flows above |

`seed/demo_flow.py` drives that activity **through the live HTTP API** (auth,
matching, network assembly, intro workflow, outcomes), so every row is
reachable from the UI. Re-runnable and resumable (`--force`, `--intros-only`).

> The knowledge graph page (`/graph`) loads real edges only — nodes and
> relationship counts come straight from `graph_edges`.

## AI configuration (no code changes)

Super Admin → **AI Configuration**:

1. **Add provider** — name, base URL (`http(s)://…`), API key, chat/embedding
   model names, purpose (`chat` / `embeddings` / `both`), timeout, retries.
   Any OpenAI-compatible endpoint works; the admin supplies the real values.
2. **Test** — pings `{base}/models`; unreachable endpoints report the error.
3. **Activate** — sets it as the default; the status badge flips to `llm`.
4. **Switch / Deactivate** — one click back to the local heuristic, or
   activate a different provider. No deploys involved.

Keys are encrypted at rest and returned only as `••••••••last4`. Usage is
recorded per model/operation in **AI Usage** (admins only).

### Recommended: Hack Club's free models

[Hack Club AI](https://ai.hackclub.com) proxies 30+ top models **free for
teens** over an OpenAI-compatible API — no billing, no vendor lock-in:

| Setting | Value |
| --- | --- |
| Base URL | `https://ai.hackclub.com/proxy/v1` |
| Chat model | `openai/gpt-4o-mini` (also: `qwen/qwen3-32b`, `google/gemini-2.5-flash`, `openai/gpt-5-mini`) |
| Embedding model | `qwen/qwen3-embedding-8b` (also: `mistralai/codestral-embed-2505`, `openai/text-embedding-3-large`) |
| Purpose | `both` (chat + embeddings in one provider) |

Add it as a provider with your Hack Club key, **Test → Activate** — every AI
surface flips to `mode: "llm"` with no code changes. Catalogs are listed
unauthenticated at `{base}/models` and `{base}/embeddings/models`.

> The demo DB ships with this provider pre-configured. If the network cannot
> reach the endpoint, the platform reports an honest `502 provider_error`
> instead of silently degrading — deactivate to fall back to the local mode.

## Tests

```bash
cd backend && ../.venv/bin/pytest tests/ -q
```

49 tests covering: registration/login/refresh/disabled accounts, RBAC across
admin & AI endpoints, tenant isolation (users, profiles, intros, discovery,
matching pools), key masking + encryption at rest + rotation, provider
switching with no-silent-fallback (502), intent interpretation both directions,
sanitization of hostile intent, weighted ranking order/sum, opt-out and
visibility hard filters, set-cover complementarity, introduction permissions,
contact-consent gating, outcome recording/verification, graph endpoints and
network listing (psycopg parameter-typing regressions).

The suite uses an isolated pgserver data dir (`backend/data/pg-test`) and never
touches the dev database.

## Security posture

- AI keys: Fernet-encrypted at rest, masked in responses, excluded from audit
  logs; never sent to the browser.
- Deterministic authorization: role gates + institution scoping on every
  route; cross-tenant reads return 404 (no enumeration).
- Consent: introductions are target-accept-only; contact details flow solely
  after acceptance; alumni opt-outs are hard exclusions in retrieval, applied
  before scoring.
- Rate limits on auth and AI endpoints; account status checked per request.

## Repository layout

```
backend/app/core/        config, db, security (Fernet), auth, rate limits, audit
backend/app/modules/     auth, profiles, ai, matching, introductions, graph,
                         opportunities, discovery, admin, analytics
backend/app/services/    ai/ (provider adapters, registry, usage),
                         matching/ (weighted engine), network_assembly/ (set-cover)
backend/migrations/      SQL migrations (auto-applied on startup)
backend/seed/            idempotent fictional seeder
backend/tests/           pytest suite
frontend/src/app/        14 routes: onboarding, assistant, networks, graph,
                         introductions, opportunities, student/alumni/admin…
docs/PLAN.md             architecture & build plan
```
