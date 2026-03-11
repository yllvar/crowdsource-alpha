-- =============================================================================
-- CrowdQuant Platform — Outcome Resolution
-- Migration 004: Target Values for Scoring
-- =============================================================================

ALTER TABLE cycles ADD COLUMN target_values BYTEA;
ALTER TABLE cycles ADD COLUMN target_hash VARCHAR(64);

COMMENT ON COLUMN cycles.target_values IS 'Compressed JSON mapping ticker -> realized_direction (0 or 1)';
