-- =============================================================================
-- CrowdQuant Platform — Foundation Schema
-- Migration 001: Core tables
-- =============================================================================

-- Enable UUID generation
CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- =============================================================================
-- Users
-- =============================================================================
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    email           VARCHAR(255) UNIQUE NOT NULL,
    display_name    VARCHAR(100) NOT NULL,
    api_key_hash    VARCHAR(128) NOT NULL,
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_users_email ON users(email);
CREATE INDEX idx_users_api_key ON users(api_key_hash);

-- =============================================================================
-- Cycles (60-minute prediction windows)
-- =============================================================================
CREATE TABLE cycles (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cycle_number    SERIAL UNIQUE,
    status          VARCHAR(20) NOT NULL DEFAULT 'OPEN'
                    CHECK (status IN ('OPEN', 'LOCKED', 'SCORING', 'ENSEMBLING', 'COMPLETE', 'FAILED')),
    opens_at        TIMESTAMPTZ NOT NULL,
    closes_at       TIMESTAMPTZ NOT NULL,
    completed_at    TIMESTAMPTZ,
    updated_by      VARCHAR(100),  -- Instance ID that holds the lock
    submission_count INTEGER DEFAULT 0,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),

    CONSTRAINT cycles_time_order CHECK (closes_at > opens_at)
);

CREATE INDEX idx_cycles_status ON cycles(status);
CREATE INDEX idx_cycles_closes_at ON cycles(closes_at);

-- =============================================================================
-- Submissions (prediction payloads stored as compressed bytea)
-- =============================================================================
CREATE TABLE submissions (
    id              UUID PRIMARY KEY,  -- Client-provided idempotency key
    cycle_id        UUID NOT NULL REFERENCES cycles(id),
    user_id         UUID NOT NULL REFERENCES users(id),
    payload         BYTEA NOT NULL,  -- Compressed prediction data (gzip parquet)
    payload_hash    VARCHAR(64) NOT NULL,  -- SHA-256 of uncompressed payload
    payload_size    INTEGER NOT NULL,  -- Compressed size in bytes
    metadata        JSONB DEFAULT '{}',  -- Model version, notes, etc.
    submitted_at    TIMESTAMPTZ DEFAULT NOW(),

    -- Soft-delete support (GDPR)
    deleted_at      TIMESTAMPTZ,
    deletion_reason VARCHAR(100),

    CONSTRAINT submissions_unique_per_cycle UNIQUE (cycle_id, user_id)
);

CREATE INDEX idx_submissions_cycle ON submissions(cycle_id) WHERE deleted_at IS NULL;
CREATE INDEX idx_submissions_user ON submissions(user_id) WHERE deleted_at IS NULL;

-- =============================================================================
-- Scores (per-submission scoring results)
-- =============================================================================
CREATE TABLE scores (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    submission_id   UUID NOT NULL REFERENCES submissions(id),
    cycle_id        UUID NOT NULL REFERENCES cycles(id),
    user_id         UUID NOT NULL REFERENCES users(id),
    log_loss        DOUBLE PRECISION,
    ece             DOUBLE PRECISION,  -- Expected Calibration Error
    brier_score     DOUBLE PRECISION,
    weight          DOUBLE PRECISION DEFAULT 1.0,  -- Scoring weight for ensemble
    scored_at       TIMESTAMPTZ DEFAULT NOW(),

    CONSTRAINT scores_unique_per_submission UNIQUE (submission_id)
);

CREATE INDEX idx_scores_cycle ON scores(cycle_id);
CREATE INDEX idx_scores_user ON scores(user_id);
CREATE INDEX idx_scores_cycle_weight ON scores(cycle_id, weight DESC);

-- =============================================================================
-- Signals (ensemble output per cycle)
-- =============================================================================
CREATE TABLE signals (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    cycle_id        UUID NOT NULL REFERENCES cycles(id),
    predictions     BYTEA NOT NULL,  -- Compressed ensemble predictions
    contributor_count INTEGER NOT NULL,
    calibration_applied BOOLEAN DEFAULT FALSE,
    calibration_error DOUBLE PRECISION,
    metadata        JSONB DEFAULT '{}',
    published_at    TIMESTAMPTZ DEFAULT NOW(),

    CONSTRAINT signals_unique_per_cycle UNIQUE (cycle_id)
);

CREATE INDEX idx_signals_published ON signals(published_at DESC);

-- =============================================================================
-- Audit log (all admin & system actions)
-- =============================================================================
CREATE TABLE audit_log (
    id              BIGSERIAL PRIMARY KEY,
    actor           VARCHAR(100) NOT NULL,  -- user_id or service name
    action          VARCHAR(50) NOT NULL,
    target_type     VARCHAR(50),
    target_id       UUID,
    details         JSONB DEFAULT '{}',
    ip_address      INET,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_audit_log_actor ON audit_log(actor);
CREATE INDEX idx_audit_log_created ON audit_log(created_at DESC);

-- =============================================================================
-- Updated-at trigger (auto-update timestamps)
-- =============================================================================
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trigger_users_updated_at
    BEFORE UPDATE ON users
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();

CREATE TRIGGER trigger_cycles_updated_at
    BEFORE UPDATE ON cycles
    FOR EACH ROW EXECUTE FUNCTION update_updated_at();
