-- 001_create_metrics_schema.sql
-- Phase 1: Network metrics hypertable
-- Database: soc (TimescaleDB)

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS timescaledb;
CREATE EXTENSION IF NOT EXISTS pg_trgm;  -- fast LIKE searches on metric_name

-- ─── network_metrics hypertable ──────────────────────────────────────────
-- High-volume time-series table for SNMP/ICMP/gNMI metrics.
-- One row per (timestamp, device, metric_name).
CREATE TABLE IF NOT EXISTS network_metrics (
    time         TIMESTAMPTZ NOT NULL,
    device_id    TEXT NOT NULL,
    site_id      TEXT NOT NULL,
    metric_name  TEXT NOT NULL,             -- e.g., 'interface.eth0.in.bytes'
    metric_type  TEXT NOT NULL CHECK (metric_type IN ('gauge', 'counter', 'rate')),
    value        DOUBLE PRECISION NOT NULL,
    labels       JSONB NOT NULL DEFAULT '{}'::jsonb,
    ingested_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Convert to hypertable: 1-day chunks
SELECT create_hypertable(
    'network_metrics',
    'time',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- Indexes (after hypertable creation; TimescaleDB rewrites these as chunk-local)
CREATE INDEX IF NOT EXISTS idx_metrics_device_time
    ON network_metrics (device_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_name_time
    ON network_metrics (metric_name, time DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_site_time
    ON network_metrics (site_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_metrics_labels_gin
    ON network_metrics USING GIN (labels jsonb_path_ops);

-- Compression: 10-20x reduction for data older than 24h
ALTER TABLE network_metrics SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'device_id, metric_name',
    timescaledb.compress_orderby = 'time DESC'
);
SELECT add_compression_policy('network_metrics', INTERVAL '24 hours', if_not_exists => TRUE);

-- Raw data retention: 7 days only (rollups hold longer history)
SELECT add_retention_policy('network_metrics', INTERVAL '7 days', if_not_exists => TRUE);

-- ─── Audit log table (immutable admin actions) ───────────────────────────
CREATE TABLE IF NOT EXISTS audit_log (
    id            BIGSERIAL PRIMARY KEY,
    timestamp     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    actor         TEXT NOT NULL,              -- user or service name
    action        TEXT NOT NULL,              -- 'login', 'config_change', 'dashboard_view', 'probe_register'
    resource      TEXT,                       -- affected resource
    ip_address    INET,
    user_agent    TEXT,
    result        TEXT NOT NULL CHECK (result IN ('success', 'failure', 'denied')),
    details       JSONB NOT NULL DEFAULT '{}'::jsonb,
    prev_hash     TEXT,                       -- hash chain (tamper-evidence)
    curr_hash     TEXT NOT NULL               -- sha256(prev_hash || canonical_json(details))
);

CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON audit_log (timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_audit_actor ON audit_log (actor, timestamp DESC);
CREATE INDEX IF NOT EXISTS idx_audit_action ON audit_log (action, timestamp DESC);
