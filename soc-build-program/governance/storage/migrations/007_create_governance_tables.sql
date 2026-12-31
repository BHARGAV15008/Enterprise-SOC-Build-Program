-- 007_create_governance_tables.sql
-- Phase 5: Multi-tenancy + credential vault + incident management tables

-- ─── tenants ────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS tenants (
    tenant_id          TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    display_name       TEXT,
    parent_tenant_id   TEXT REFERENCES tenants(tenant_id) ON DELETE SET NULL,
    tenant_type         TEXT NOT NULL DEFAULT 'organization',  -- organization|client|site
    status             TEXT NOT NULL DEFAULT 'active',          -- active|suspended|deleted
    metadata           JSONB NOT NULL DEFAULT '{}'::jsonb,
    max_devices        INTEGER NOT NULL DEFAULT 0,              -- 0=unlimited
    max_users          INTEGER NOT NULL DEFAULT 0,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_tenants_parent ON tenants (parent_tenant_id);
CREATE INDEX IF NOT EXISTS idx_tenants_type ON tenants (tenant_type);
CREATE INDEX IF NOT EXISTS idx_tenants_status ON tenants (status);

-- ─── credentials (encrypted vault) ──────────────────────────────────────────
-- Note: the encrypted_secret column stores the Fernet-encrypted blob.
-- The plaintext secret is NEVER stored in this table.
-- API responses return only the metadata columns (never encrypted_secret).
CREATE TABLE IF NOT EXISTS credentials (
    cred_id            TEXT PRIMARY KEY,
    name               TEXT NOT NULL,
    cred_type          TEXT NOT NULL,           -- snmp_v2c|snmp_v3|ssh_key|api_token|...
    tenant_id          TEXT NOT NULL REFERENCES tenants(tenant_id),
    description        TEXT DEFAULT '',
    encrypted_secret   BYTEA NOT NULL,          -- Fernet-encrypted blob
    secret_hash        TEXT NOT NULL,           -- SHA-256 of plaintext (change detection)
    created_by         TEXT NOT NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_used_at       TIMESTAMPTZ,
    last_used_by       TEXT,
    rotation_due_at    TIMESTAMPTZ,
    access_count       INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_creds_tenant ON credentials (tenant_id);
CREATE INDEX IF NOT EXISTS idx_creds_type ON credentials (cred_type);
CREATE INDEX IF NOT EXISTS idx_creds_rotation ON credentials (rotation_due_at) WHERE rotation_due_at IS NOT NULL;
-- NEVER create an index that exposes the secret. The encrypted_secret column
-- is only accessed by cred_id (primary key lookup).

-- ─── parent_incidents ───────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS parent_incidents (
    incident_id        TEXT PRIMARY KEY,
    title              TEXT NOT NULL,
    severity           TEXT NOT NULL,           -- critical|high|medium|low|info
    status             TEXT NOT NULL DEFAULT 'open',  -- open|acknowledged|investigating|resolved|closed|false_positive
    root_cause_device   TEXT,
    root_cause_metric   TEXT,
    symptom            TEXT,
    blast_radius        JSONB NOT NULL DEFAULT '[]'::jsonb,
    child_alert_count  INTEGER NOT NULL DEFAULT 0,
    correlation_group_id TEXT,
    tenant_id          TEXT NOT NULL REFERENCES tenants(tenant_id),
    rca_incident_id    TEXT,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    acknowledged_at    TIMESTAMPTZ,
    acknowledged_by    TEXT,
    resolved_at        TIMESTAMPTZ,
    resolved_by        TEXT,
    resolution_note    TEXT DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_incidents_status ON parent_incidents (status);
CREATE INDEX IF NOT EXISTS idx_incidents_severity ON parent_incidents (severity);
CREATE INDEX IF NOT EXISTS idx_incidents_tenant ON parent_incidents (tenant_id);
CREATE INDEX IF NOT EXISTS idx_incidents_root_device ON parent_incidents (root_cause_device);
CREATE INDEX IF NOT EXISTS idx_incidents_created_at ON parent_incidents (created_at DESC);

-- ─── incident_child_alerts (links alerts to parent incidents) ───────────────
CREATE TABLE IF NOT EXISTS incident_child_alerts (
    id                 BIGSERIAL PRIMARY KEY,
    incident_id        TEXT NOT NULL REFERENCES parent_incidents(incident_id) ON DELETE CASCADE,
    alert_id           TEXT NOT NULL,
    rule_id            TEXT,
    device_id          TEXT,
    severity           TEXT,
    description        TEXT,
    suppressed         BOOLEAN NOT NULL DEFAULT TRUE,
    timestamp          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (incident_id, alert_id)
);
CREATE INDEX IF NOT EXISTS idx_child_alerts_incident ON incident_child_alerts (incident_id);
CREATE INDEX IF NOT EXISTS idx_child_alerts_alert ON incident_child_alerts (alert_id);
CREATE INDEX IF NOT EXISTS idx_child_alerts_device ON incident_child_alerts (device_id);
