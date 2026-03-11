-- =============================================================================
-- CrowdQuant Platform — GDPR Compliance Schema
-- Migration 002: Data deletion requests + retention policies
-- =============================================================================

-- =============================================================================
-- Data Deletion Requests
-- =============================================================================
CREATE TABLE data_deletion_requests (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id             UUID REFERENCES users(id) ON DELETE CASCADE,
    request_type        VARCHAR(20) NOT NULL
                        CHECK (request_type IN ('EXPORT', 'DELETE')),
    status              VARCHAR(20) DEFAULT 'PENDING'
                        CHECK (status IN ('PENDING', 'PROCESSING', 'COMPLETE', 'FAILED')),
    verification_token  VARCHAR(64) UNIQUE NOT NULL,
    requested_at        TIMESTAMPTZ DEFAULT NOW(),
    completed_at        TIMESTAMPTZ,
    error_message       TEXT
);

CREATE INDEX idx_deletion_requests_user ON data_deletion_requests(user_id);
CREATE INDEX idx_deletion_requests_status ON data_deletion_requests(status);

-- =============================================================================
-- View: Active submissions (excludes soft-deleted)
-- =============================================================================
CREATE VIEW active_submissions AS
SELECT * FROM submissions WHERE deleted_at IS NULL;

-- =============================================================================
-- Retention Policy Function
-- Soft-deletes submissions older than 90 days
-- =============================================================================
CREATE OR REPLACE FUNCTION enforce_retention() RETURNS void AS $$
DECLARE
    affected_count INTEGER;
BEGIN
    UPDATE submissions
    SET deleted_at = NOW(),
        deletion_reason = 'RETENTION_POLICY'
    WHERE submitted_at < NOW() - INTERVAL '90 days'
    AND deleted_at IS NULL;

    GET DIAGNOSTICS affected_count = ROW_COUNT;

    -- Log the retention action
    IF affected_count > 0 THEN
        INSERT INTO audit_log (actor, action, details)
        VALUES (
            'system:retention',
            'ENFORCE_RETENTION',
            jsonb_build_object(
                'submissions_deleted', affected_count,
                'retention_days', 90
            )
        );
    END IF;
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- User Deletion Function (GDPR Article 17 — Right to Erasure)
-- =============================================================================
CREATE OR REPLACE FUNCTION gdpr_delete_user(target_user_id UUID) RETURNS void AS $$
BEGIN
    -- Soft-delete submissions (keep structure for scoring integrity)
    UPDATE submissions
    SET deleted_at = NOW(),
        deletion_reason = 'GDPR_REQUEST',
        payload = NULL,  -- Remove actual prediction data
        metadata = '{}'
    WHERE user_id = target_user_id
    AND deleted_at IS NULL;

    -- Anonymize user record
    UPDATE users
    SET email = 'deleted-' || id::text || '@anonymized.local',
        display_name = 'Deleted User',
        api_key_hash = 'DELETED',
        is_active = FALSE
    WHERE id = target_user_id;

    -- Log the action
    INSERT INTO audit_log (actor, action, target_type, target_id, details)
    VALUES (
        'system:gdpr',
        'USER_DELETED',
        'user',
        target_user_id,
        jsonb_build_object('reason', 'gdpr_request')
    );
END;
$$ LANGUAGE plpgsql;
