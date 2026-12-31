-- 004_create_topology_tables.sql
-- Phase 2: Topology storage tables (devices, links, snapshots, changes)

-- ─── devices ───────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS devices (
    id              TEXT PRIMARY KEY,              -- stable UUID (from MAC or hostname hash)
    hostname        TEXT NOT NULL,
    ip_address      INET NOT NULL,
    mac_address     MACADDR,
    device_type     TEXT NOT NULL DEFAULT 'unknown',  -- router|switch|firewall|server|iot|unknown
    vendor          TEXT NOT NULL DEFAULT 'unknown',
    model           TEXT,
    site_id         TEXT NOT NULL DEFAULT '',
    snmp_responds   BOOLEAN NOT NULL DEFAULT FALSE,
    sys_descr       TEXT,
    sys_object_id   TEXT,
    first_seen      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (ip_address, mac_address)
);
CREATE INDEX IF NOT EXISTS idx_devices_site ON devices (site_id);
CREATE INDEX IF NOT EXISTS idx_devices_type ON devices (device_type);
CREATE INDEX IF NOT EXISTS idx_devices_vendor ON devices (vendor);
CREATE INDEX IF NOT EXISTS idx_devices_last_seen ON devices (last_seen DESC);

-- ─── topology_links ────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS topology_links (
    id              BIGSERIAL PRIMARY KEY,
    src_device_id   TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    dst_device_id   TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
    src_port        TEXT,
    dst_port        TEXT,
    link_type       TEXT NOT NULL DEFAULT 'L2',    -- L2 | L3
    protocol        TEXT NOT NULL DEFAULT 'LLDP',  -- LLDP|CDP|BGP|OSPF|ARP|STATIC
    metric          INTEGER,
    state           TEXT NOT NULL DEFAULT 'up',     -- up | down | admin-down
    first_seen      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_seen       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (src_device_id, dst_device_id, src_port, dst_port, protocol)
);
CREATE INDEX IF NOT EXISTS idx_links_src ON topology_links (src_device_id);
CREATE INDEX IF NOT EXISTS idx_links_dst ON topology_links (dst_device_id);
CREATE INDEX IF NOT EXISTS idx_links_protocol ON topology_links (protocol);
CREATE INDEX IF NOT EXISTS idx_links_state ON topology_links (state);

-- ─── topology_snapshots ────────────────────────────────────────────────────
-- A snapshot stores the entire graph as JSON for historical comparison
CREATE TABLE IF NOT EXISTS topology_snapshots (
    snapshot_id     BIGSERIAL PRIMARY KEY,
    taken_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    device_count    INTEGER NOT NULL,
    link_count      INTEGER NOT NULL,
    graph_hash      TEXT NOT NULL,                  -- canonical SHA256 of graph structure
    graph_json      JSONB NOT NULL                  -- full graph (nodes + edges)
);
CREATE INDEX IF NOT EXISTS idx_snapshots_taken_at ON topology_snapshots (taken_at DESC);
CREATE INDEX IF NOT EXISTS idx_snapshots_hash ON topology_snapshots (graph_hash);

-- ─── topology_changes (TimescaleDB hypertable) ─────────────────────────────
CREATE TABLE IF NOT EXISTS topology_changes (
    time            TIMESTAMPTZ NOT NULL,
    snapshot_id     BIGINT REFERENCES topology_snapshots(snapshot_id),
    change_type     TEXT NOT NULL,                 -- DEVICE_ADD|DEVICE_REMOVE|LINK_ADD|LINK_REMOVE|LINK_STATE_CHANGE
    device_id       TEXT REFERENCES devices(id) ON DELETE SET NULL,
    link_signature  TEXT,                          -- "src->dst:protocol:port:port"
    severity        TEXT NOT NULL DEFAULT 'low',   -- low|medium|high|critical
    details         JSONB NOT NULL DEFAULT '{}'::jsonb,
    detected_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
-- Convert to hypertable for efficient time-based queries
-- (TimescaleDB extension should already be enabled from migration 001)
SELECT create_hypertable(
    'topology_changes', 'time',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);
CREATE INDEX IF NOT EXISTS idx_changes_device ON topology_changes (device_id, time DESC);
CREATE INDEX IF NOT EXISTS idx_changes_type ON topology_changes (change_type, time DESC);
CREATE INDEX IF NOT EXISTS idx_changes_severity ON topology_changes (severity, time DESC);

-- Retain topology changes for 365 days
SELECT add_retention_policy('topology_changes', INTERVAL '365 days', if_not_exists => TRUE);

-- Compression for old change records
ALTER TABLE topology_changes SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'change_type, severity',
    timescaledb.compress_orderby = 'time DESC'
);
SELECT add_compression_policy('topology_changes', INTERVAL '7 days', if_not_exists => TRUE);
