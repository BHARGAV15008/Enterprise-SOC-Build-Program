-- 002_create_flows_schema.sql
-- Phase 1: Network flow records (NetFlow v5/v9, IPFIX, sFlow)

-- flow_records hypertable: high-volume (100k+ flows/sec)
CREATE TABLE IF NOT EXISTS flow_records (
    time           TIMESTAMPTZ NOT NULL,
    src_ip         INET NOT NULL,
    dst_ip         INET NOT NULL,
    src_port       INTEGER,
    dst_port       INTEGER,
    protocol       SMALLINT,                  -- 6=TCP, 17=UDP, 1=ICMP
    bytes          BIGINT NOT NULL,
    packets        BIGINT NOT NULL,
    src_asn        INTEGER,
    dst_asn        INTEGER,
    application     TEXT,                       -- 'https', 'dns', 'ssh', etc.
    direction      TEXT NOT NULL CHECK (direction IN ('inbound', 'outbound', 'internal')),
    device_id      TEXT NOT NULL,
    site_id        TEXT NOT NULL,
    ingested_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Hypertable: 1-hour chunks (flow volume justifies smaller chunks)
SELECT create_hypertable(
    'flow_records',
    'time',
    chunk_time_interval => INTERVAL '1 hour',
    if_not_exists => TRUE
);

CREATE INDEX IF NOT EXISTS idx_flows_srcip_time ON flow_records (src_ip, time DESC);
CREATE INDEX IF NOT EXISTS idx_flows_dstip_time ON flow_records (dst_ip, time DESC);
CREATE INDEX IF NOT EXISTS idx_flows_device_time ON flow_records (device_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_flows_protocol_time ON flow_records (protocol, time DESC);

-- Compression: high compression ratio for flow data (mostly numeric)
ALTER TABLE flow_records SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'device_id, protocol, direction',
    timescaledb.compress_orderby = 'time DESC'
);
SELECT add_compression_policy('flow_records', INTERVAL '4 hours', if_not_exists => TRUE);

-- Raw flow retention: 7 days (1-min rollup holds 30 days)
SELECT add_retention_policy('flow_records', INTERVAL '7 days', if_not_exists => TRUE);
