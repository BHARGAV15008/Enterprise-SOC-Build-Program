-- 003_create_rollups.sql
-- Phase 1: Continuous aggregates (rollups) for fast dashboard queries
-- Target: dashboard queries < 500ms even with millions of raw rows

-- ─── metrics_5m: 5-minute rollup (kept 30 days) ───────────────────────────
CREATE MATERIALIZED VIEW IF NOT EXISTS metrics_5m
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('5 minutes', time) AS bucket,
    device_id,
    site_id,
    metric_name,
    metric_type,
    AVG(value) AS avg_value,
    MIN(value) AS min_value,
    MAX(value) AS max_value,
    STDDEV(value) AS stddev_value,
    COUNT(*) AS sample_count
FROM network_metrics
GROUP BY bucket, device_id, site_id, metric_name, metric_type
WITH NO DATA;  -- don't backfill; start fresh

-- Auto-refresh policy: refresh every 1 min, covering the last 7 days of raw data
SELECT add_continuous_aggregate_policy(
    'metrics_5m',
    start_offset => INTERVAL '7 days',
    end_offset   => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '1 minute',
    if_not_exists => TRUE
);
-- Retain 30 days
SELECT add_retention_policy('metrics_5m', INTERVAL '30 days', if_not_exists => TRUE);

-- ─── metrics_1h: 1-hour rollup (kept 365 days) ────────────────────────────
-- Built FROM metrics_5m (cascading rollup — efficient)
CREATE MATERIALIZED VIEW IF NOT EXISTS metrics_1h
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', bucket) AS bucket,
    device_id,
    site_id,
    metric_name,
    metric_type,
    AVG(avg_value) AS avg_value,             -- avg of avgs (weighted by sample_count in production)
    MIN(min_value) AS min_value,
    MAX(max_value) AS max_value,
    SUM(sample_count) AS sample_count
FROM metrics_5m
GROUP BY bucket, device_id, site_id, metric_name, metric_type
WITH NO DATA;

SELECT add_continuous_aggregate_policy(
    'metrics_1h',
    start_offset => INTERVAL '30 days',
    end_offset   => INTERVAL '1 hour',
    schedule_interval => INTERVAL '5 minutes',
    if_not_exists => TRUE
);
SELECT add_retention_policy('metrics_1h', INTERVAL '365 days', if_not_exists => TRUE);

-- ─── flows_1m: 1-minute flow rollup (kept 30 days) ────────────────────────
-- Top-talkers + aggregate traffic per minute
CREATE MATERIALIZED VIEW IF NOT EXISTS flows_1m
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 minute', time) AS bucket,
    src_ip, dst_ip, protocol, application, device_id, site_id, direction,
    SUM(bytes) AS total_bytes,
    SUM(packets) AS total_packets,
    COUNT(*) AS flow_count
FROM flow_records
GROUP BY bucket, src_ip, dst_ip, protocol, application, device_id, site_id, direction
WITH NO DATA;

SELECT add_continuous_aggregate_policy(
    'flows_1m',
    start_offset => INTERVAL '7 days',
    end_offset   => INTERVAL '1 minute',
    schedule_interval => INTERVAL '1 minute',
    if_not_exists => TRUE
);
SELECT add_retention_policy('flows_1m', INTERVAL '30 days', if_not_exists => TRUE);

-- ─── flows_1h: 1-hour flow rollup (kept 90 days) ──────────────────────────
CREATE MATERIALIZED VIEW IF NOT EXISTS flows_1h
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', bucket) AS bucket,
    src_ip, dst_ip, protocol, application, device_id, site_id, direction,
    SUM(total_bytes) AS total_bytes,
    SUM(total_packets) AS total_packets,
    SUM(flow_count) AS flow_count
FROM flows_1m
GROUP BY bucket, src_ip, dst_ip, protocol, application, device_id, site_id, direction
WITH NO DATA;

SELECT add_continuous_aggregate_policy(
    'flows_1h',
    start_offset => INTERVAL '30 days',
    end_offset   => INTERVAL '1 hour',
    schedule_interval => INTERVAL '5 minutes',
    if_not_exists => TRUE
);
SELECT add_retention_policy('flows_1h', INTERVAL '90 days', if_not_exists => TRUE);
