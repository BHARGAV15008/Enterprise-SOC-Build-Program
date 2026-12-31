# Enterprise SOC Build Program — Reference Implementation & Operations Dashboard

> **REF:** `SOC-EN-2026-01` · **Target Scale:** Hybrid On-Prem + AWS/Azure (5,000–25,000 endpoints)
> **Status:** Complete Enterprise Platform — Backend (`soc-build-program/`) + Next.js 16 Dashboard (`soc-web-dashboard/`)

An end-to-end reference implementation for an **Enterprise Security Operations Center (SOC) & Network Operations Platform**, combining Wazuh HA, Elasticsearch ILM, Kibana, 20 MITRE-mapped Sigma detections, TheHive + Shuffle SOAR, MISP threat intelligence, high-scale ingestion, L2/L3 network topology discovery, AIOps root-cause correlation, compliance automation, multi-tenant governance, and a live 11-section Next.js 16 web console.

---

## Repository Structure

```text
.
├── soc-build-program/          # Core SOC platform (Wazuh, ES, Kibana, Sigma, SOAR, AIOps, Discovery, Governance, Docker, Tests)
├── soc-web-dashboard/          # Next.js 16 + TypeScript + Tailwind + Recharts + Cytoscape.js web UI (D1–D11)
├── docs/
│   └── screenshots/            # Dashboard screenshots (D1–D11)
├── LICENSE                     # Proprietary License — All Rights Reserved
├── .gitignore                  # Root ignore rules (Python, Node.js, Next.js, Docker, secrets)
├── CONTRIBUTING.md             # Contribution & validation guidelines
└── SECURITY.md                 # Security policy & vulnerability reporting
```

---

## Dashboard Screenshots (D1–D11)

### D1 — Executive Overview
Program KPIs (MTTD, MTTR, MITRE Coverage, CMM Level), 7-day trends, alert volume by severity, and top MITRE tactics.

![D1 Executive Overview](docs/screenshots/01-executive-overview.png)

### D2 — SOC Operations
24-hour alert queue depth, analyst shift utilization, escalation rate trends, false-positive rates, and top rules by volume.

![D2 SOC Operations](docs/screenshots/02-soc-operations.png)

### D3 — Alert Triage
Live MITRE-tagged alert queue (`WZ-S001`–`WZ-S020`), tactic breakdown, top source IPs, and threat-intel enrichment summary.

![D3 Alert Triage](docs/screenshots/03-alert-triage.png)

### D4 — Threat Hunter
MITRE ATT&CK coverage heatmap across 14 tactics, 30-day retro-search sweep results, hunt backlog, and intel-enriched events.

![D4 Threat Hunter](docs/screenshots/04-threat-hunter.png)

### D5 — Rule Health
Detection-to-incident ratio gauge, alerts per rule, zero-fire rules, rule-age histogram, and Sigma change log.

![D5 Rule Health](docs/screenshots/05-rule-health.png)

### D6 — MITRE ATT&CK Coverage
All 20 Sigma rules (`WZ-S001`–`WZ-S020`) organized by MITRE ATT&CK tactic with coverage metrics.

![D6 MITRE ATT&CK Coverage](docs/screenshots/06-mitre-coverage.png)

### D7 — Network Topology
Interactive Cytoscape.js L2/L3 network topology graph with link utilization, chokepoints, device inspector, and topology changes.

![D7 Network Topology](docs/screenshots/07-network-topology.png)

### D8 — AIOps Console
Anomaly detection, alert correlation & storm suppression (dedup), capacity forecasting, and AI Natural-Language Root Cause Assistant.

![D8 AIOps Console](docs/screenshots/08-aiops-console.png)

### D9 — Incident Console
Parent incident grouping (80% noise reduction), blast-radius correlation, and SOAR response workflow tracking.

![D9 Incident Console](docs/screenshots/09-incident-console.png)

### D10 — Compliance & Reports
SOC 2, ISO 27001, and NIST 800-53 control coverage (30 controls), gap analysis, and automated PDF/CSV evidence reporting.

![D10 Compliance & Reports](docs/screenshots/10-compliance-reporting.png)

### D11 — Governance
Multi-tenant isolation, RBAC roles, OIDC / SAML 2.0 / LDAP authentication, hash-chained audit log, and MSP usage metering.

![D11 Governance](docs/screenshots/11-governance.png)

---

## Platform Capabilities & Build Phases

| Phase | Highlights |
|---|---|
| **Original SOC** | Wazuh HA cluster, 20 Sigma rules (`WZ-S001`–`WZ-S020`), 5 Kibana dashboards, Shuffle + TheHive SOAR, MISP + OTX + CISA intel, 6 IR/operator runbooks, BOM, CMM evidence pack |
| **Phase 1 — High-Scale Ingestion** | FastAPI ingestion gateway (JWT + rate limiter + circuit breaker), Redis Streams queue, TimescaleDB hypertables + CAGGs, batch writer, remote probe |
| **Phase 2 — Discovery & Topology** | SNMP pollers (LLDP/CDP/Bridge/ARP/BGP/OSPF/IF/sysDescr), subnet auto-discovery, NetworkX topology graph, change detector, CMDB reconciler |
| **Phase 3 — AIOps & Correlation** | Isolation Forest + Z-score anomaly detection, temporal/topology/MITRE correlation, storm suppression, RootCauseAnalyzer, NL Root Cause Assistant |
| **Phase 4 — Compliance & Identity** | SHA-256 hash-chained audit log, PDF/CSV compliance reports, SOC 2 / ISO 27001 / NIST 800-53, SAML 2.0 SP, LDAP/AD, 4 RBAC roles |
| **Phase 5 — Multi-Tenancy & Vault** | SQL-level tenant isolation, Fernet AES-256 credential vault, parent incident grouping |
| **Phase 6 — Scale, DR & MSP** | Kafka adapter, gNMI streaming telemetry, cross-region DR playbook, capacity forecasting, Cytoscape.js topology, PWA, ML drift detection, STP monitoring |

---

## Quick Start

### 1. Core SOC Platform (`soc-build-program/`)

```bash
cd soc-build-program

# Validate artifacts (Sigma + YAML + JSON + NDJSON + BOM)
make validate

# Run unit tests
make unit-tests

# Bring up the Docker Compose stack (Wazuh + ES + Kibana + MISP + TheHive + Shuffle)
make up

# Run end-to-end tests
make e2e
```

### 2. Web Dashboard (`soc-web-dashboard/`)

```bash
cd soc-web-dashboard

# Install dependencies
npm install

# Start development server at http://localhost:3000
npm run dev
```

To connect the dashboard to a live backend API instead of mock data:

```bash
NEXT_PUBLIC_API_URL=http://localhost:8080 npm run dev
```

---

## Documentation & Policies

- [Core Platform README](soc-build-program/README.md)
- [Web Dashboard README](soc-web-dashboard/README.md)
- [Final Project Summary](soc-build-program/FINAL_PROJECT_SUMMARY.md)
- [Contributing Guidelines](CONTRIBUTING.md)
- [Security Policy](SECURITY.md)

## License

Proprietary — All Rights Reserved. See [LICENSE](LICENSE) for full terms.
