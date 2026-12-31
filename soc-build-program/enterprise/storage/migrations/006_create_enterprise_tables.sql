-- 006_create_enterprise_tables.sql
-- Phase 4: Enterprise tables (generated reports + compliance status)

-- ─── generated_reports ──────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS generated_reports (
    report_id     TEXT PRIMARY KEY,
    framework     TEXT NOT NULL,         -- soc2 | iso27001 | nist800-53
    format        TEXT NOT NULL,         -- pdf | csv
    period_start  TIMESTAMPTZ NOT NULL,
    period_end    TIMESTAMPTZ NOT NULL,
    generated_by  TEXT NOT NULL,
    generated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    file_path     TEXT NOT NULL,
    file_size     BIGINT,
    checksum      TEXT,                  -- SHA-256 of the file
    status        TEXT DEFAULT 'completed'  -- pending | completed | failed
);
CREATE INDEX IF NOT EXISTS idx_reports_framework ON generated_reports (framework);
CREATE INDEX IF NOT EXISTS idx_reports_generated_at ON generated_reports (generated_at DESC);
CREATE INDEX IF NOT EXISTS idx_reports_generated_by ON generated_reports (generated_by);

-- ─── compliance_status ─────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS compliance_status (
    framework     TEXT NOT NULL,
    control_id    TEXT NOT NULL,
    control_name  TEXT NOT NULL,
    status        TEXT NOT NULL,          -- satisfied | partial | gap
    evidence      JSONB,
    last_checked  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (framework, control_id)
);
CREATE INDEX IF NOT EXISTS idx_compliance_status ON compliance_status (status);
CREATE INDEX IF NOT EXISTS idx_compliance_framework ON compliance_status (framework);
