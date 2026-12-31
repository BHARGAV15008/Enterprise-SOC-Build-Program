-- 005_create_aiops_tables.sql
-- Phase 3: AIOps tables (anomaly scores, correlation groups, RCA reports, suppressed alerts)

-- ─── anomaly_scores ─────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS anomaly_scores (
    time          TIMESTAMPTZ NOT NULL,
    device_id     TEXT NOT NULL,
    metric_name   TEXT NOT NULL,
    score         DOUBLE PRECISION NOT NULL,    -- 0.0 (normal) to 1.0 (anomalous)
    is_anomaly    BOOLEAN NOT NULL,
    expected      DOUBLE PRECISION,
    observed      DOUBLE PRECISION NOT NULL,
    algorithm     TEXT NOT NULL DEFAULT 'zscore',
    model_version TEXT
);
SELECT create_hypertable('anomaly_scores', 'time',
    chunk_time_interval => INTERVAL '1 day', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_anomaly_device_metric ON anomaly_scores (device_id, metric_name, time DESC);
CREATE INDEX IF NOT EXISTS idx_anomaly_is_anomaly ON anomaly_scores (is_anomaly, time DESC) WHERE is_anomaly = TRUE;
SELECT add_retention_policy('anomaly_scores', INTERVAL '30 days', if_not_exists => TRUE);
ALTER TABLE anomaly_scores SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'device_id, metric_name',
    timescaledb.compress_orderby = 'time DESC'
);
SELECT add_compression_policy('anomaly_scores', INTERVAL '24 hours', if_not_exists => TRUE);

-- ─── alert_correlations ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS alert_correlations (
    group_id           TEXT PRIMARY KEY,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    alert_count        INTEGER NOT NULL,
    correlation_score  DOUBLE PRECISION NOT NULL,
    root_device        TEXT,
    root_alert_id      TEXT,
    member_alerts      JSONB NOT NULL DEFAULT '[]'::jsonb,
    status             TEXT NOT NULL DEFAULT 'open'  -- open | acknowledged | closed
);
CREATE INDEX IF NOT EXISTS idx_corr_root_device ON alert_correlations (root_device);
CREATE INDEX IF NOT EXISTS idx_corr_status ON alert_correlations (status);
CREATE INDEX IF NOT EXISTS idx_corr_created_at ON alert_correlations (created_at DESC);

-- ─── rca_reports ────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS rca_reports (
    incident_id          TEXT PRIMARY KEY,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    affected_device_id   TEXT NOT NULL,
    affected_device_hostname TEXT,
    symptom              TEXT,
    root_cause_device    TEXT,
    root_cause_metric    TEXT,
    root_cause_score     DOUBLE PRECISION,
    blast_radius         JSONB,
    explanation          TEXT,
    recommended_action   TEXT,
    confidence           DOUBLE PRECISION,
    alert_ids            JSONB,
    correlation_group_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_rca_affected ON rca_reports (affected_device_id);
CREATE INDEX IF NOT EXISTS idx_rca_created_at ON rca_reports (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_rca_confidence ON rca_reports (confidence DESC);

-- ─── suppressed_alerts ──────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS suppressed_alerts (
    time                TIMESTAMPTZ NOT NULL,
    alert_id            TEXT NOT NULL,
    device_id           TEXT,
    rule_id             TEXT,
    suppressed_by       TEXT NOT NULL,    -- device_id of the failed core device
    suppression_reason  TEXT,
    expires_at          TIMESTAMPTZ,
    original_alert      JSONB
);
SELECT create_hypertable('suppressed_alerts', 'time',
    chunk_time_interval => INTERVAL '1 day', if_not_exists => TRUE);
CREATE INDEX IF NOT EXISTS idx_suppressed_device ON suppressed_alerts (device_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_suppressed_by ON suppressed_alerts (suppressed_by);
SELECT add_retention_policy('suppressed_alerts', INTERVAL '30 days', if_not_exists => TRUE);
