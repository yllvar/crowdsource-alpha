-- =============================================================================
-- CrowdQuant Platform — Data Ingestion & Features
-- Migration 003: Assets and Feature Sets
-- =============================================================================

CREATE TABLE assets (
    ticker          VARCHAR(20) PRIMARY KEY,
    name            VARCHAR(100),
    asset_class     VARCHAR(20) DEFAULT 'crypto', -- crypto, equity, forex
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- Seed some initial assets
INSERT INTO assets (ticker, name) VALUES 
('BTC/USDT', 'Bitcoin'),
('ETH/USDT', 'Ethereum'),
('SOL/USDT', 'Solana'),
('BNB/USDT', 'Binance Coin'),
('ARB/USDT', 'Arbitrum'),
('OP/USDT', 'Optimism'),
('MATIC/USDT', 'Polygon'),
('LINK/USDT', 'Chainlink'),
('DOT/USDT', 'Polkadot'),
('AVAX/USDT', 'Avalanche')
ON CONFLICT DO NOTHING;

-- Storage for generated features per cycle
CREATE TABLE cycle_features (
    cycle_id        UUID PRIMARY KEY REFERENCES cycles(id),
    payload         BYTEA NOT NULL, -- Compressed Parquet/CSV of features
    payload_hash    VARCHAR(64) NOT NULL,
    feature_count   INTEGER NOT NULL,
    generated_at    TIMESTAMPTZ DEFAULT NOW()
);

-- Index for analytics
CREATE INDEX idx_features_generated ON cycle_features(generated_at DESC);
