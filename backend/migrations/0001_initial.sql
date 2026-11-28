-- AlumniMeet AI — initial schema (PostgreSQL 16 + pgvector)
-- All IDs are UUIDs generated server-side. Timestamps are timestamptz.

CREATE EXTENSION IF NOT EXISTS vector;

-- --------------------------------------------------------------------------- #
-- Tenancy & identity
-- --------------------------------------------------------------------------- #
CREATE TABLE institutions (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name            text NOT NULL,
    slug            text NOT NULL UNIQUE,
    domain          text,
    status          text NOT NULL DEFAULT 'active' CHECK (status IN ('active','suspended')),
    settings        jsonb NOT NULL DEFAULT '{}',
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE users (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id  uuid REFERENCES institutions(id) ON DELETE SET NULL, -- NULL for super admins
    email           text NOT NULL,
    password_hash   text NOT NULL,
    full_name       text NOT NULL,
    role            text NOT NULL CHECK (role IN ('SUPER_ADMIN','INSTITUTION_ADMIN','STUDENT','ALUMNI')),
    status          text NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled','pending')),
    avatar_url      text,
    bio             text,
    phone           text,
    visibility      text NOT NULL DEFAULT 'institution'
                    CHECK (visibility IN ('public','institution','private')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now(),
    last_login_at   timestamptz
);
CREATE UNIQUE INDEX users_email_key ON users (lower(email));
CREATE INDEX users_institution_idx ON users (institution_id, role);

CREATE TABLE refresh_tokens (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    jti         text NOT NULL UNIQUE,
    expires_at  timestamptz NOT NULL,
    revoked     boolean NOT NULL DEFAULT false,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- --------------------------------------------------------------------------- #
-- Reference data
-- --------------------------------------------------------------------------- #
CREATE TABLE departments (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id  uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    name            text NOT NULL,
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (institution_id, name)
);

CREATE TABLE industries (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL UNIQUE,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE skills (
    id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name        text NOT NULL,
    slug        text NOT NULL UNIQUE,
    category    text,
    created_at  timestamptz NOT NULL DEFAULT now()
);

-- --------------------------------------------------------------------------- #
-- Profiles
-- --------------------------------------------------------------------------- #
CREATE TABLE student_profiles (
    user_id             uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    institution_id      uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    program             text,                    -- e.g. "B.Tech Computer Science"
    department          text,
    graduation_year     int,                     -- expected graduation
    current_year        int,
    interests           jsonb NOT NULL DEFAULT '[]',
    goals               jsonb NOT NULL DEFAULT '[]',
    building            jsonb NOT NULL DEFAULT '[]',   -- projects being built
    support_needs       jsonb NOT NULL DEFAULT '[]',
    onboarding_answers  jsonb NOT NULL DEFAULT '{}',   -- raw conversational answers
    visibility          text NOT NULL DEFAULT 'institution'
                        CHECK (visibility IN ('public','institution','private')),
    embedding           vector,                  -- dimensionless: set by active embedding model
    embedding_model     text,
    embedding_updated_at timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE alumni_profiles (
    user_id                 uuid PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    institution_id          uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    graduation_year         int NOT NULL,
    department              text,
    current_org             text,
    role_title              text,
    industry                text,
    skills                  jsonb NOT NULL DEFAULT '[]',   -- [{name, level?}]
    expertise               jsonb NOT NULL DEFAULT '[]',   -- [{name, years?}]
    projects                jsonb NOT NULL DEFAULT '[]',
    professional_interests  jsonb NOT NULL DEFAULT '[]',
    mentorship_preferences  jsonb NOT NULL DEFAULT '{}',   -- {topics, formats, cadence}
    availability_status     text NOT NULL DEFAULT 'available'
                            CHECK (availability_status IN ('available','limited','unavailable')),
    available_hours_week    int NOT NULL DEFAULT 2,
    available_slots         jsonb NOT NULL DEFAULT '[]',   -- e.g. ["weekends","evenings"]
    can_provide             jsonb NOT NULL DEFAULT '[]',   -- capability slugs
    opportunities_offered   jsonb NOT NULL DEFAULT '[]',
    opt_out_categories      jsonb NOT NULL DEFAULT '[]',   -- domains to exclude from recs
    accepts_students        boolean NOT NULL DEFAULT true,
    verified                boolean NOT NULL DEFAULT false,
    verified_by             uuid REFERENCES users(id),
    verified_at             timestamptz,
    cv_path                 text,
    visibility              text NOT NULL DEFAULT 'institution'
                            CHECK (visibility IN ('public','institution','private')),
    embedding               vector,
    embedding_model         text,
    embedding_updated_at    timestamptz,
    created_at              timestamptz NOT NULL DEFAULT now(),
    updated_at              timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX alumni_skills_idx ON alumni_profiles USING gin (skills);
CREATE INDEX alumni_provide_idx ON alumni_profiles USING gin (can_provide);
CREATE INDEX alumni_availability_idx ON alumni_profiles (availability_status, accepts_students);

-- --------------------------------------------------------------------------- #
-- Projects & opportunities
-- --------------------------------------------------------------------------- #
CREATE TABLE projects (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id  uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    owner_user_id   uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title           text NOT NULL,
    summary         text,
    domain          text,
    status          text NOT NULL DEFAULT 'active'
                    CHECK (status IN ('planning','active','paused','completed')),
    skills_needed   jsonb NOT NULL DEFAULT '[]',
    tags            jsonb NOT NULL DEFAULT '[]',
    embedding       vector,
    embedding_model text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE opportunities (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id  uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    publisher_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title           text NOT NULL,
    summary         text NOT NULL,
    description     text,
    type            text NOT NULL CHECK (type IN
                    ('mentorship','internship','research','collaboration','funding','job','event','other')),
    domain          text,
    skills_required jsonb NOT NULL DEFAULT '[]',
    location        text,
    is_active       boolean NOT NULL DEFAULT true,
    expires_at      timestamptz,
    embedding       vector,
    embedding_model text,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX opportunities_active_idx ON opportunities (institution_id, is_active);

-- --------------------------------------------------------------------------- #
-- Knowledge graph (explicit edge tables; entity refs are polymorphic typed UUIDs)
-- --------------------------------------------------------------------------- #
CREATE TABLE graph_edges (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id      uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    src_type            text NOT NULL,   -- STUDENT|ALUMNI|SKILL|PROJECT|NEED|OPPORTUNITY|COMPANY|INDUSTRY|DEPARTMENT|GOAL|USER
    src_id              uuid NOT NULL,
    rel_type            text NOT NULL,   -- HAS_SKILL|WORKING_ON|NEEDS|HAS_EXPERTISE|CAN_PROVIDE|WORKS_AT|INTERESTED_IN|KNOWS|MATCHED_WITH|MENTORED|PARTICIPATES_IN|BELONGS_TO|PUBLISHED
    dst_type            text NOT NULL,
    dst_id              uuid NOT NULL,
    metadata            jsonb NOT NULL DEFAULT '{}',
    source              text NOT NULL DEFAULT 'user' CHECK (source IN ('user','ai','system','seed')),
    verification_status text NOT NULL DEFAULT 'unverified'
                        CHECK (verification_status IN ('verified','unverified','disputed')),
    visibility          text NOT NULL DEFAULT 'institution'
                        CHECK (visibility IN ('public','institution','private')),
    consent_status      text NOT NULL DEFAULT 'not_required'
                        CHECK (consent_status IN ('not_required','pending','granted','revoked')),
    created_by          uuid REFERENCES users(id),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX graph_edges_unique
    ON graph_edges (institution_id, src_type, src_id, rel_type, dst_type, dst_id);
CREATE INDEX graph_edges_src_idx ON graph_edges (institution_id, src_type, src_id);
CREATE INDEX graph_edges_dst_idx ON graph_edges (institution_id, dst_type, dst_id);
CREATE INDEX graph_edges_rel_idx ON graph_edges (institution_id, rel_type);

-- --------------------------------------------------------------------------- #
-- AI provider configuration (encrypted credentials)
-- --------------------------------------------------------------------------- #
CREATE TABLE ai_providers (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    name                text NOT NULL,
    base_url            text NOT NULL,
    api_key_encrypted   text,                 -- Fernet ciphertext; never returned by APIs
    api_key_hint        text,                 -- masked display form (last 4 chars)
    model_name          text,
    embedding_model_name text,
    organization_id     text,
    custom_headers      jsonb NOT NULL DEFAULT '{}',
    purpose             text NOT NULL DEFAULT 'both' CHECK (purpose IN ('chat','embeddings','both')),
    is_chat_default     boolean NOT NULL DEFAULT false,
    is_embeddings_default boolean NOT NULL DEFAULT false,
    status              text NOT NULL DEFAULT 'untested' CHECK (status IN ('untested','healthy','error')),
    last_test_at        timestamptz,
    last_success_at     timestamptz,
    last_error          text,
    timeout_seconds     real NOT NULL DEFAULT 45,
    max_retries         int NOT NULL DEFAULT 2,
    requests_per_minute int NOT NULL DEFAULT 60,
    fallback_enabled    boolean NOT NULL DEFAULT false,  -- admin must opt IN to fallback
    is_archived         boolean NOT NULL DEFAULT false,
    created_by          uuid REFERENCES users(id),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE ai_usage (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    provider_id         uuid REFERENCES ai_providers(id) ON DELETE SET NULL,
    operation           text NOT NULL,   -- chat|embedding|intent|explanation|summary|search
    model               text,
    user_id             uuid REFERENCES users(id) ON DELETE SET NULL,
    institution_id      uuid REFERENCES institutions(id) ON DELETE SET NULL,
    prompt_tokens       int,
    completion_tokens   int,
    total_tokens        int,
    latency_ms          int,
    success             boolean NOT NULL DEFAULT true,
    error_message       text,
    estimated_cost      numeric(12,6),   -- only when admin configured pricing
    created_at          timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX ai_usage_rollup_idx ON ai_usage (provider_id, created_at);

-- --------------------------------------------------------------------------- #
-- Requests, recommendations, networks
-- --------------------------------------------------------------------------- #
CREATE TABLE student_requests (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id  uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    student_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    raw_text        text NOT NULL,
    intent          jsonb NOT NULL DEFAULT '{}',   -- validated structured intent
    mode            text NOT NULL DEFAULT 'llm' CHECK (mode IN ('llm','local')),
    status          text NOT NULL DEFAULT 'confirmed'
                    CHECK (status IN ('draft','confirmed','matched','archived')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE recommendations (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id  uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    request_id      uuid REFERENCES student_requests(id) ON DELETE CASCADE,
    direction       text NOT NULL CHECK (direction IN ('student_to_alumni','alumni_to_student')),
    subject_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,   -- who the search is for
    candidate_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,   -- who is recommended
    score           real NOT NULL,
    score_breakdown jsonb NOT NULL DEFAULT '{}',
    explanation     text,
    signals         jsonb NOT NULL DEFAULT '[]',   -- grounded evidence used in the explanation
    status          text NOT NULL DEFAULT 'new'
                    CHECK (status IN ('new','shortlisted','contacted','dismissed')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    UNIQUE (request_id, candidate_id)
);
CREATE INDEX recommendations_candidate_idx ON recommendations (candidate_id);
CREATE INDEX recommendations_subject_idx ON recommendations (subject_id, direction);

CREATE TABLE support_networks (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id  uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    request_id      uuid REFERENCES student_requests(id) ON DELETE SET NULL,
    student_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title           text NOT NULL,
    summary         text,
    requirements    jsonb NOT NULL DEFAULT '[]',   -- slots to cover
    coverage_pct    real NOT NULL DEFAULT 0,
    status          text NOT NULL DEFAULT 'proposed'
                    CHECK (status IN ('proposed','confirmed','active','completed','archived')),
    created_by_mode text NOT NULL DEFAULT 'llm' CHECK (created_by_mode IN ('llm','local')),
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE support_network_members (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    network_id      uuid NOT NULL REFERENCES support_networks(id) ON DELETE CASCADE,
    member_id       uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role            text NOT NULL,           -- e.g. "Computer Vision Mentor"
    rationale       text NOT NULL,           -- why this person was selected
    contribution    text,
    score           real NOT NULL DEFAULT 0,
    status          text NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','invited','accepted','declined','replaced')),
    UNIQUE (network_id, member_id)
);

-- --------------------------------------------------------------------------- #
-- Introductions, collaborations, outcomes
-- --------------------------------------------------------------------------- #
CREATE TABLE introductions (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id  uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    requester_id    uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,  -- student (or alumni)
    target_id       uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,  -- recipient
    network_id      uuid REFERENCES support_networks(id) ON DELETE SET NULL,
    recommendation_id uuid REFERENCES recommendations(id) ON DELETE SET NULL,
    message         text NOT NULL,
    context         jsonb NOT NULL DEFAULT '{}',  -- request intent, expected contribution
    status          text NOT NULL DEFAULT 'pending'
                    CHECK (status IN ('pending','more_info_requested','accepted','declined','withdrawn')),
    response_message text,
    responded_at    timestamptz,
    created_at      timestamptz NOT NULL DEFAULT now(),
    updated_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX introductions_target_idx ON introductions (target_id, status);

CREATE TABLE collaborations (
    id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id      uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    introduction_id     uuid UNIQUE REFERENCES introductions(id) ON DELETE SET NULL,
    title               text NOT NULL,
    goal                text NOT NULL,
    expected_contribution text,
    timeline            jsonb NOT NULL DEFAULT '{}',  -- {start, end, milestones: []}
    status              text NOT NULL DEFAULT 'active'
                        CHECK (status IN ('active','completed','cancelled')),
    progress_pct        int NOT NULL DEFAULT 0 CHECK (progress_pct BETWEEN 0 AND 100),
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE collaboration_participants (
    collaboration_id uuid NOT NULL REFERENCES collaborations(id) ON DELETE CASCADE,
    user_id          uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role             text NOT NULL DEFAULT 'participant',
    PRIMARY KEY (collaboration_id, user_id)
);

CREATE TABLE outcomes (
    id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    institution_id    uuid NOT NULL REFERENCES institutions(id) ON DELETE CASCADE,
    collaboration_id  uuid REFERENCES collaborations(id) ON DELETE CASCADE,
    type              text NOT NULL CHECK (type IN
                    ('mentorship_completed','internship_secured','funding_guidance_received',
                     'project_collaboration_initiated','research_collaboration_completed',
                     'industry_introduction_completed','other')),
    description       text,
    reported_by       uuid NOT NULL REFERENCES users(id),
    verified          boolean NOT NULL DEFAULT false,
    verified_by       uuid REFERENCES users(id),
    feedback_rating   int CHECK (feedback_rating BETWEEN 1 AND 5),
    feedback_text     text,
    occurred_at       timestamptz NOT NULL DEFAULT now(),
    created_at        timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX outcomes_type_idx ON outcomes (institution_id, type);

-- --------------------------------------------------------------------------- #
-- Audit logs & notifications
-- --------------------------------------------------------------------------- #
CREATE TABLE audit_logs (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    actor_id        uuid,
    action          text NOT NULL,
    entity_type     text,
    entity_id       text,
    institution_id  uuid,
    before_state    jsonb,
    after_state     jsonb,
    request_ip      text,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX audit_action_idx ON audit_logs (action, created_at DESC);
CREATE INDEX audit_inst_idx ON audit_logs (institution_id, created_at DESC);

CREATE TABLE notifications (
    id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    type            text NOT NULL,
    title           text NOT NULL,
    body            text,
    link            text,
    read            boolean NOT NULL DEFAULT false,
    created_at      timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX notifications_user_idx ON notifications (user_id, read, created_at DESC);
