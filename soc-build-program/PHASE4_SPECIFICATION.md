# Phase 4 Specification — Enterprise UX & Compliance

**Phase:** 4 of 4 (FINAL)
**Goal:** Close Pillar 6 (UI/UX & Reporting, 5.5 → 8.5) and Pillar 4 (Enterprise Security, 7.0 → 9.0). Bring platform to ~83% enterprise readiness.
**Duration estimate:** 8 weeks (Weeks 33–40)
**Backward compatibility:** Mandatory — all prior phases remain operational.

---

## 1. Problem Statement

Phases 1–3 added the ingestion pipeline, topology discovery, and AIOps intelligence. But the platform still lacks:

- **PDF/CSV compliance reports** — auditors require formal PDF reports for SOC 2, ISO 27001, NIST 800-53. Currently zero report generation capability.
- **SAML 2.0 SSO** — enterprise customers require SAML (OIDC alone is insufficient for legacy AD/ADFS environments).
- **Immutable audit logs** — admin actions (login, config change, dashboard view) are not hash-chained or tamper-evident.
- **Interactive topology UI** — Phase 2's topology API has no frontend visualization. Engineers need a visual graph.
- **AIOps dashboard** — Phase 3's anomaly/correlation/RCA API has no frontend dashboard.
- **Mobile app** — on-call engineers need push notifications + acknowledge from mobile.

Phase 4 closes all these gaps.

---

## 2. Architecture

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                          ENTERPRISE SERVICES                                  │
│                                                                              │
│  ┌────────────────────┐  ┌────────────────────┐  ┌────────────────────────┐ │
│  │ Report Generator    │  │ Compliance Engine  │  │ SSO Adapter             │ │
│  │ (WeasyPrint + CSV)  │  │ (SOC2/ISO27001/    │  │ (SAML 2.0 + OIDC + LDAP)│ │
│  │                    │  │  NIST800-53)       │  │                        │ │
│  │ - Scheduled PDF    │  │ - Template library │  │ - Keycloak SP           │ │
│  │ - On-demand CSV    │  │ - Evidence mapping │  │ - SAML assertions       │ │
│  │ - Email delivery   │  │ - Gap analysis     │  │ - LDAP/AD fallback       │ │
│  └─────────┬──────────┘  └─────────┬──────────┘  └───────────┬────────────┘ │
│            │                       │                        │               │
│  ┌─────────▼──────────────────────▼────────────────────────▼────────────┐   │
│  │ Audit Log Manager                                                      │   │
│  │  - Hash-chained (SHA-256, each entry links to previous)              │   │
│  │  - Tamper-evident (verification API checks chain integrity)          │   │
│  │  - Admin actions: login, config change, dashboard view, probe reg     │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          ENTERPRISE GATEWAY (FastAPI)                         │
│                                                                              │
│  POST /v1/reports/generate          — generate PDF/CSV on demand             │
│  GET  /v1/reports                   — list generated reports                │
│  GET  /v1/reports/{id}/download     — download report file                   │
│  GET  /v1/compliance/templates      — list compliance templates              │
│  GET  /v1/compliance/{framework}    — compliance status for a framework      │
│  POST /v1/compliance/{framework}/gap — run gap analysis                      │
│  GET  /v1/audit/log                 — query immutable audit log               │
│  GET  /v1/audit/verify              — verify hash chain integrity             │
│  POST /v1/auth/saml/login           — SAML 2.0 login endpoint                 │
│  POST /v1/auth/ldap/bind            — LDAP/AD authentication                  │
└──────────────────────────────────────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          NEXT.JS DASHBOARD (UPDATED)                          │
│                                                                              │
│  Existing 6 sections (D1-D5 + MITRE) + 3 NEW:                               │
│  D7 — Network Topology (interactive Cytoscape.js graph from Phase 2 API)    │
│  D8 — AIOps Console (anomalies + correlations + RCA from Phase 3 API)      │
│  D9 — Compliance Reports (generate + download PDF/CSV)                        │
└──────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Component Design

### 3.1 Report Generator (`enterprise/reporting/`)

**PDF generation:** Uses ReportLab (pure Python, no system deps) for structured reports with:
- Cover page (title, date, classification, customer name)
- Table of contents
- Executive summary
- KPI tables (MTTD, MTTR, MITRE coverage, alert volume)
- Topology snapshot (embedded Cytoscape graph as PNG)
- Anomaly timeline charts
- Incident summary table
- Compliance evidence appendix

**CSV export:** Direct query → CSV (pandas `to_csv`). For audit evidence that must be machine-readable.

**Scheduling:** Cron-based. Weekly (Monday 07:00), monthly (1st of month), quarterly (for compliance audits). Reports are stored in `/var/lib/soc/reports/` and emailed to the GRC distribution list.

**On-demand:** `POST /v1/reports/generate` with `framework=soc2`, `format=pdf`, `period=2026-Q4`.

### 3.2 Compliance Engine (`enterprise/compliance/`)

**Framework support:** SOC 2 Type II, ISO 27001:2022, NIST 800-53 Rev 5.

**Each framework defines:**
- A set of control families (e.g., SOC 2: CC1–CC9, plus Security, Availability, Confidentiality)
- Per-control evidence requirements (what data/artifacts prove compliance)
- A mapping from platform capabilities → control satisfaction

**Evidence collection:**
- MITRE coverage report → SOC 2 CC7.1 (system monitoring)
- MTTD/MTTR KPIs → SOC 2 A1.2 (availability monitoring)
- SOAR playbook execution log → SOC 2 CC7.3 (incident response)
- Audit log hash chain → SOC 2 CC6.1 (logical access)
- Topology change history → SOC 2 CC8.1 (change management)
- mTLS + OIDC config → SOC 2 CC6.6 (transmission protection)

**Gap analysis:** For each control, the engine checks whether the evidence exists. If not, it emits a gap with a remediation recommendation.

### 3.3 SSO Adapter (`enterprise/sso/`)

**SAML 2.0:**
- Service Provider (SP) metadata endpoint: `GET /v1/auth/saml/metadata`
- Assertion Consumer Service (ACS): `POST /v1/auth/saml/acs`
- Uses `python3-saml` (PySAML2) for XML signature validation
- Supports IdP-initiated + SP-initiated SSO
- Maps SAML attributes (email, groups) → internal roles (admin, noc_operator, read_only_auditor)

**OIDC (already in Phase 1):**
- Existing Keycloak integration remains unchanged
- New: token introspection endpoint for API gateways

**LDAP/AD:**
- `POST /v1/auth/ldap/bind` with username + password
- Uses `ldap3` library (pure Python, no system OpenLDAP needed)
- Supports: simple bind, SASL, LDAPS (TLS)
- Group-based role mapping (e.g., CN=SOC-Admins → admin role)

**Role model:**
| Role | Permissions |
|---|---|
| `admin` | Full access: all endpoints, config changes, report generation |
| `noc_operator` | Read + acknowledge alerts, run SOAR playbooks, generate on-demand reports |
| `read_only_auditor` | Read-only access to dashboards, reports, audit log (no config changes) |
| `probe` | Ingest-only (Phase 1 token auth, no UI access) |

### 3.4 Audit Log Manager (`enterprise/audit/`)

**Hash chain design:**
```
entry_1: hash_1 = SHA256("GENESIS" | actor_1 | action_1 | details_1)
entry_2: hash_2 = SHA256(hash_1 | actor_2 | action_2 | details_2)
entry_3: hash_3 = SHA256(hash_2 | actor_3 | action_3 | details_3)
...
```

**Tamper detection:** `GET /v1/audit/verify` walks the chain from the first entry, recomputing each hash. If any hash doesn't match, the tampered entry is identified.

**Tracked actions:**
| Action | Description |
|---|---|
| `LOGIN` | User authentication (success/failure) |
| `LOGOUT` | User session end |
| `CONFIG_CHANGE` | Any Ansible playbook run, Wazuh config update |
| `DASHBOARD_VIEW` | Access to sensitive dashboards (D1 Executive, D9 Compliance) |
| `REPORT_GENERATE` | PDF/CSV report generation |
| `REPORT_DOWNLOAD` | Report file download |
| `PROBE_REGISTER` | New probe enrollment |
| `SOAR_EXECUTE` | SOAR playbook manual trigger |
| `ROLE_CHANGE` | User role assignment/revocation |

**Storage:** TimescaleDB `audit_log` table (already created in Phase 1 migration 001). Phase 4 adds the hash chain + verification API.

### 3.5 Next.js Dashboard Updates

Three new pages consuming Phase 2 + Phase 3 APIs:

**D7 — Network Topology:**
- Cytoscape.js interactive graph (zoom, pan, click-to-inspect)
- Color-coded by device type (router=blue, switch=green, firewall=red, server=gray)
- Real-time topology changes highlighted
- Click a device → side panel with neighbors + blast radius
- "What if this fails?" blast radius simulator

**D8 — AIOps Console:**
- Anomaly feed (real-time, filtered by device/metric/severity)
- Correlation groups (expandable alert clusters)
- RCA reports (with NL explanation text)
- NL Root Cause Assistant chat sidebar
- Suppressed alerts (storm context)

**D9 — Compliance Reports:**
- Framework selector (SOC 2 / ISO 27001 / NIST 800-53)
- Evidence status dashboard (green/yellow/red per control)
- Generate report button (PDF/CSV)
- Report history (download past reports)
- Gap analysis (controls not yet satisfied + remediation)

---

## 4. Database Schema (migration 006)

```sql
-- Generated reports (metadata + file path)
CREATE TABLE generated_reports (
    report_id     TEXT PRIMARY KEY,
    framework     TEXT NOT NULL,         -- soc2 | iso27001 | nist800-53
    format        TEXT NOT NULL,         -- pdf | csv
    period_start  TIMESTAMPTZ NOT NULL,
    period_end    TIMESTAMPTZ NOT NULL,
    generated_by  TEXT NOT NULL,         -- user or "scheduler"
    generated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    file_path     TEXT NOT NULL,
    file_size     BIGINT,
    checksum      TEXT,                  -- SHA-256 of the file
    status        TEXT DEFAULT 'completed'  -- pending | completed | failed
);

-- Compliance framework control status
CREATE TABLE compliance_status (
    framework     TEXT NOT NULL,
    control_id    TEXT NOT NULL,
    control_name  TEXT NOT NULL,
    status        TEXT NOT NULL,          -- satisfied | partial | gap
    evidence      JSONB,
    last_checked  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (framework, control_id)
);
```

---

## 5. API Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/v1/reports/generate` | POST | Generate PDF/CSV report on demand |
| `/v1/reports` | GET | List generated reports |
| `/v1/reports/{id}/download` | GET | Download report file |
| `/v1/compliance/templates` | GET | List compliance frameworks |
| `/v1/compliance/{framework}` | GET | Compliance status for a framework |
| `/v1/compliance/{framework}/gap` | POST | Run gap analysis |
| `/v1/audit/log` | GET | Query audit log (with filters) |
| `/v1/audit/verify` | GET | Verify hash chain integrity |
| `/v1/auth/saml/metadata` | GET | SAML SP metadata XML |
| `/v1/auth/saml/acs` | POST | SAML assertion consumer |
| `/v1/auth/ldap/bind` | POST | LDAP/AD authentication |

---

## 6. Backward Compatibility

Phase 4 is **strictly additive**:
- Reuses Phase 1's TimescaleDB (new tables in same database)
- Reuses Phase 2's topology API (read-only from the Next.js dashboard)
- Reuses Phase 3's AIOps API (read-only from the Next.js dashboard)
- Existing OIDC auth continues to work alongside new SAML/LDAP
- No changes to existing Sigma rules, SOAR playbooks, or dashboards

---

## 7. New Dependencies

| Dependency | Version | Purpose |
|---|---|---|
| `reportlab` | 4.2+ | PDF generation (pure Python, no system deps) |
| `ldap3` | 2.9+ | LDAP/AD authentication |
| `cryptography` | 43+ | SAML XML signature validation |

SAML: `python3-saml` (PySAML2) is optional — only needed if SAML SSO is enabled. The SSO adapter gracefully degrades to OIDC-only when PySAML2 isn't installed.
