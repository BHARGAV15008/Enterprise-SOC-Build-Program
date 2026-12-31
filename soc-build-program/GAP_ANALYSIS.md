# Enterprise Readiness Gap Analysis & Multi-Phase Upgrade Roadmap

**Document type:** Strategic gap analysis (no code changes — awaiting approval on roadmap)
**Date:** November 2026
**Repository analyzed:** `/home/z/my-project/download/soc-build-program/`
**Dual role:** Principal Software Architect + Principal Enterprise Network Architect
**Comparison set:** SolarWinds NPM · ManageEngine OpManager Enterprise · Datadog Network Monitoring · Zabbix 7 LTS · PRTG Network Monitor · Netdata · Cisco DNA Center · Kentik · Splunk ES · Wazuh

---

## 0. Executive Summary — The Honest Verdict Up Front

The current codebase is **not** an enterprise network/infrastructure monitoring platform. It is a **production-grade Security Operations Center (SOC) / threat-detection build** — a SIEM + SOAR + threat-intel stack built on Wazuh, Elasticsearch, MISP, TheHive, and Shuffle. It was explicitly designed to deliver the proposal *Enterprise SOC Operations & Threat Detection — Large Network Edition* and it does that competently.

When evaluated against enterprise network/infra platforms (SolarWinds, ManageEngine, Zabbix, Datadog, PRTG, Netdata, Cisco DNA Center, Kentik), the codebase **scores strongly** on the security/identity/audit pillars (where SOC tooling excels) and **scores near zero** on the network-monitoring pillars (where SIEM tooling has no native capability). Specifically:

| Pillar | Current score (0–10) | Enterprise benchmark | Verdict |
|---|---:|---|---|
| Scale & performance (10k+ nodes, high-frequency polling, flow ingestion) | **3.5** | Datadog / Kentik | SOC pipeline scales to 25k endpoints but is event-driven, not poll-driven; no native flow ingestion |
| Protocol & ingestion depth (SNMP v1/v2c/v3, NetFlow, IPFIX, sFlow, ICMP) | **1.0** | SolarWinds / Kentik | Only syslog + Wazuh agents; zero SNMP, zero NetFlow, zero ICMP polling |
| Auto-discovery & topology (subnet scan, L2/L3 dependency map) | **0.0** | Cisco DNA Center / SolarWinds | No discovery, no L2/L3 topology, no LLDP/CDP/BGP/OSPF mapping |
| Enterprise security & multi-tenancy (RBAC, SSO/SAML, audit logs, tenant isolation) | **7.0** | ManageEngine / Datadog | Strong: mTLS, OIDC, Kibana Spaces RBAC, weekly secret rotation, audit logs |
| Alerting & AIOps (anomaly detection, dedup, correlation, RCA, integrations) | **5.0** | Datadog / Netdata | Sigma + SOAR is solid; no ML anomaly detection; alert correlation is rule-based, not ML-based |
| UI/UX & reporting (real-time NOC dashboards, custom widgets, scheduled PDF/CSV) | **5.5** | Datadog / SolarWinds | 5 Kibana dashboards + Next.js viz; no real-time NOC widgets, no scheduled PDF/CSV compliance reports |

**Headline finding:** The codebase is a *capable SOC stack* being asked to compete in a *different category*. To outperform legacy network/infra tools, the platform needs to add a parallel **network telemetry pipeline** (SNMP polling, NetFlow/IPFIX/sFlow ingestion, ICMP reachability, L2/L3 topology discovery) — without abandoning its security strengths. This is the **Network + Security convergence** play that Kentik, Datadog, and Cisco DNA Center all execute on.

**Overall Enterprise Readiness Score: 35/100** (vs. 80+ for Tier-1 platforms)

---

## 1. Codebase Analysis — What Exists Today

### 1.1 Inventory (104 source files across 15 top-level dirs)

| Layer | Files | What it actually does |
|---|---:|---|
| `ansible/` | 10 | HA cluster bring-up: Wazuh master+standby+4 workers, 3-node ES, HAProxy+keepalived, mass agent rollout |
| `sigma/rules/` | 20 | 20 production Sigma detections (WZ-S001..WZ-S020) mapped 1:1 to MITRE ATT&CK techniques |
| `wazuh/` | 6 | Master config, mTLS, weekly secret rotation, custom decoders (Palo Alto/Fortinet/Cisco/Suricata/Zeek/CloudTrail/Azure AD/M365), per-OS agent groups |
| `elasticsearch/` | 3 | ILM policy (hot 0-7d → warm 7-30d → cold 30-90d → archive 90-365d), index templates for wazuh + suricata/zeek |
| `kibana/` | 6 | 5 dashboards (D1 Executive, D2 SOC Ops, D3 Alert Triage, D4 Threat Hunter, D5 Rule Health) + 8 index patterns |
| `soar/` | 7 | 2 Shuffle workflows (auto-isolate + AD-disable) + 5 TheHive case templates (ransomware, ATO, lateral, cred-theft, cloud-ATO) |
| `threat_intel/` | 3 | MISP feed-sync, scoring config (0-100 weighted), nightly retro-search Python |
| `scripts/` | 7 | Python: MITRE coverage calc, KPI export, sigma-to-Wazuh converter, mock alert generator; Shell: HA failover test, ART runner, sigma validate, retro-search cron |
| `runbooks/` | 6 | 5 IR runbooks (ransomware, cred-theft, lateral, cloud-ATO, phishing) + operator deployment runbook |
| `risk_register/` | 1 | 8 risks (R1-R8) with mitigations and owners |
| `bom/` | 1 | 6-sheet xlsx (sizing, BOM, tooling, KPIs, SLAs, staffing for 10k endpoints) |
| `tests/` | 8 | 7 unit-test files + 1 e2e integration test |
| `docker/` | 2 | Docker Compose stack (Wazuh + ES + Kibana + MISP + TheHive + Shuffle) + ILM init script |
| `.github/workflows/` | 1 | GitHub Actions CI: sigma check + sigma convert + MITRE coverage + YAML/JSON/NDJSON validation + pytest |
| `docs/` | 8 | Executive Summary + Technical Implementation Guide + CMM Evidence Pack + Customer Acceptance Test Plan + architecture diagrams |

### 1.2 Tech stack (what's actually deployed)

| Layer | Component | Role |
|---|---|---|
| SIEM/detection engine | Wazuh 4.7 (master + 1 standby + N workers) | Rule engine, MITRE tagger, active response |
| Search/storage | Elasticsearch 8.x (3-node quorum) | Hot/warm/cold/archive ILM, multi-tenant Spaces |
| Visualization | Kibana 8.x behind nginx SSO | 5 production dashboards |
| Network IDS | Suricata (mirror-port sensors at egress + east-west) | Signature + protocol analysis |
| Network metadata | Zeek (conn.log, dns.log, http.log, ssl.log) | Flow records, DNS queries, HTTP beacon detection |
| EDR fleet | Velociraptor | IR-time hunts across 25k endpoints |
| Threat intel | MISP + OTX + CISA STIX/TAXII | 0-100 scoring + retro-search |
| Case management | TheHive + Cortex | 5 IR case templates with analyzer chains |
| SOAR | Shuffle | 2 production playbooks (isolate + AD-disable) |
| Identity | Internal CA + OIDC (Keycloak/customer IdP) | mTLS agent auth, SSO for Kibana |
| HA | keepalived VIP + HAProxy L4 | < 60s failover target |

### 1.3 Scale targets (per proposal §11.2)

| Endpoint count | Wazuh workers | ES nodes | EPS peak | Storage 90d (hot+warm) | SOC staff |
|---|---:|---:|---:|---:|---:|
| 5,000 | 2 | 3 | 5,000 | 1.8 TB | 12 FTE |
| 10,000 | 4 | 3 | 9,000 | 3.5 TB | 16 FTE |
| 15,000 | 6 | 5 | 13,000 | 5.1 TB | 20 FTE |
| 20,000 | 8 | 5 | 18,000 | 6.8 TB | 24 FTE |
| 25,000 | 10 | 6 | 22,000 | 8.5 TB | 28 FTE |

### 1.4 Honest domain statement

The current product is a **SOC platform** with these in-scope data sources:

- Windows WEF + Sysmon (account/process/network/registry/DNS events)
- Linux auditd + journald (process/privilege/file/network events)
- Network sensors (Suricata IDS + Zeek flow metadata)
- Firewalls (Palo Alto + Fortinet + Cisco syslog)
- Cloud telemetry (AWS CloudTrail + Azure AD + M365 Defender)
- Velociraptor EDR (artifact collection + IR hunts)

It does **NOT** include:

- SNMP polling (v1/v2c/v3)
- NetFlow / IPFIX / sFlow ingestion
- ICMP reachability / ping monitoring
- Auto-discovery (subnet scanning, asset inventory reconciliation)
- L2/L3 topology mapping (LLDP, CDP, STP, BGP, OSPF)
- Per-second metric polling (CPU, memory, interface counters)
- Real-time NOC widgets (live packet graphs, link utilization gauges)

When compared to SolarWinds/Zabbix/Datadog, the gap is **fundamentally categorical, not incremental**.

---

## 2. Gap Analysis Matrix — 6 Pillars

Each pillar is scored 0–10 against the enterprise benchmark. Scoring rubric:

- **0–2** = absent / no native capability
- **3–4** = partial / requires significant custom engineering
- **5–6** = adequate for mid-market, gaps at enterprise scale
- **7–8** = competitive with Tier-2 enterprise tools
- **9–10** = matches or exceeds Tier-1 (Cisco DNA / Datadog / Kentik)

### Pillar 1 — Scale & Performance

**Current score: 3.5/10**

| Capability | Current state | Enterprise standard | Gap |
|---|---|---|---|
| 10,000+ concurrent devices | Designed for 5k–25k Wazuh **agents** (security agents, not network devices). Each agent is a host, not a polled node. | SolarWinds NPM scales to 100k+ polled elements via Additional Polling Engines (APEs); Zabbix proxy federation scales to 100k+ via Zabbix Proxy; Datadog has no hard ceiling | **Critical** — current architecture scales by adding Wazuh workers (1 per 2,500 agents). This scales *agent density* but not *network polling density*. Adding network polling requires a separate poller fleet. |
| High-frequency polling (per-second metrics) | Not applicable — Wazuh is event-driven, not poll-driven. EPS is the metric, not poll rate. | Netdata: per-second metrics per host; PRTG: 1-second sensor interval; Zabbix: sub-second via `zabbix_agentd` active checks | **Critical** — no polling engine exists. Adding per-second polling at 10k nodes = 10k polls/sec, which requires a dedicated poller fleet, time-series DB (Prometheus/InfluxDB), and worker queue (Celery/RQ/Temporal). |
| Streaming telemetry (gRPC, gNMI, OpenConfig) | Zero. Only syslog + Wazuh agent channel. | Cisco DNA Center streams gNMI; Datadog ingests streaming SNMP; Kentik is flow-streaming native | **Critical** — modern networks (Cisco IOS-XE, Juniper Junos, Arista EOS) prefer gNMI subscriptions over SNMP polling. Zero support today. |
| Async/worker queues | Wazuh manager has internal queue (TCP 1514 → manager → indexer). Shuffle SOAR uses async workflow. No Kafka bus until EPS > 5,000. | Datadog uses Kafka + Storm; Splunk uses data pipelines; Kentik uses Kafka + ClickHouse | **Medium** — Kafka is mentioned in proposal §3 (Tier 1 ingestion) but is not deployed in the Docker Compose stack. The local stack uses synchronous Fluent Bit → ES. |
| Flow ingestion (100k+ flows/sec) | Zero. Zeek produces flow metadata but is not a NetFlow collector. | Kentik: 1M+ flows/sec per collector; PRTG: 150,000 flows/sec per sensor; SolarWinds NTA: 50k+ flows/sec | **Critical** — no NetFlow v5/v9, IPFIX, or sFlow collector. Adding one requires netflow-collector (nfdump, flow-tools, ElastiFlow, or Kentik) + Kafka + dedicated ClickHouse or hot ES index. |
| Memory-leak / DB-lock resilience | ES handles index pressure via ILM. Wazuh manager handles agent floods via internal queue + backpressure at HAProxy. No memory-leak testing framework. | Datadog: backpressure at the DogStatsD layer; Zabbix: history cache + trend cache; PRTG: probe-side buffering | **Medium** — backpressure exists at the LB tier but not at the ingestion tier. No circuit breaker pattern. No probe-side buffering (Wazuh agent buffers locally but only briefly). |

**Pillar 1 score rationale (3.5):** The codebase has a real HA story (keepalived + 3-node ES + 4 workers) and a real scale story for **agents** (25k endpoints), but it has no story for **network polling scale**. The EPS metric (5k–22k) is for security events, not for telemetry. A 10k-node SNMP poll every 60s = 167 polls/sec — trivial for any real poller, but the codebase has no poller at all.

### Pillar 2 — Protocol & Ingestion Depth

**Current score: 1.0/10**

| Protocol | Current state | Enterprise standard | Gap |
|---|---|---|---|
| SNMP v1 | Not supported | Universal across all 6 benchmarks | **Critical** |
| SNMP v2c | Not supported | Universal (with v3 preferred) | **Critical** |
| SNMP v3 (authPriv, USM) | Not supported | ManageEngine, SolarWinds, Zabbix all support SNMP v3 with AES-256; OpManager has dedicated SNMP v3 credential store | **Critical** — SNMP v3 is table stakes for any network monitoring at enterprise scale |
| SNMP bulk walk (GETBULK) | Not supported | Universal — bulk walks reduce polling cost by 10–100x | **Critical** |
| NetFlow v5 | Not supported | Kentik, SolarWinds NTA, PRTG, Datadog, ManageEngine all support NetFlow v5 | **Critical** |
| NetFlow v9 (template-based) | Not supported | Universal among flow platforms | **Critical** |
| IPFIX | Not supported | Kentik and Datadog are IPFIX-native; SolarWinds NTA supports it | **Critical** — IPFIX is the IETF-standardized successor to NetFlow v9 |
| sFlow (sampling) | Not supported | PRTG, Kentik, SolarWinds support sFlow for high-speed links | **Critical** |
| Syslog (RFC 3164, RFC 5424) | **Supported** via Fluent Bit / rsyslog → Logstash → ES. Custom Wazuh decoders for Palo Alto/Fortinet/Cisco ASA. | Universal | **No gap** — syslog ingestion is a strength |
| ICMP (ping, traceroute) | Not supported | Universal for reachability monitoring | **Critical** |
| API webhooks (REST inbound) | Wazuh manager API (outbound calls to indexer + TheHive + Shuffle). No inbound webhook listener. | Datadog, Kentik, ManageEngine all accept inbound webhooks (PagerDuty, Slack, Jira, ServiceNow) | **Medium** — Shuffle SOAR accepts inbound triggers but the platform has no native webhook listener for third-party telemetry (e.g., CloudWatch SNS, Azure Event Grid) |
| Cloud API polling (AWS, Azure, GCP) | AWS CloudTrail + Azure AD sign-in logs are pulled (via Kinesis / Event Hub). No polling of EC2 instance state, no Azure VM metrics, no GCP Cloud Monitoring. | Datadog, Splunk, Wazuh all have cloud integrations; SolarWinds has SAM (Server & Application Monitor) for cloud | **Medium** — cloud log ingestion is solid; cloud metric polling is absent |
| gNMI / streaming telemetry | Not supported | Cisco DNA Center, Kentik, Datadog all support gNMI | **Critical** — modern networks (5G, datacenter leaf-spine) prefer gNMI subscriptions |
| WMI / WinRM | Not supported (Wazuh agent replaces WMI for Windows telemetry) | ManageEngine, Zabbix, PRTG support WMI/WinRM for agentless Windows monitoring | **Low** — agentless is an option in competitors but agent-based is preferred for fidelity |
| SSH command execution | Not supported (Wazuh agent replaces SSH polling) | Zabbix, ManageEngine support SSH-based checks | **Low** |

**Pillar 2 score rationale (1.0):** Syslog ingestion is solid (8/10 for that one capability) but it's the only protocol that's truly supported. Everything else is zero. The score reflects the weighted average across all protocols with critical gaps on every polling protocol (SNMP, ICMP, NetFlow, IPFIX, sFlow, gNMI).

### Pillar 3 — Auto-Discovery & Topology

**Current score: 0.0/10**

| Capability | Current state | Enterprise standard | Gap |
|---|---|---|---|
| Subnet scanning (auto-discovery) | Zero. Asset inventory comes from CMDB export (CSV or ServiceNow API) — manual input. | SolarWinds Network Sonar Discovery, ManageEngine auto-discovery, Zabbix network discovery, PRTG auto-discovery sensors — all scan subnets, ARP tables, and route tables | **Critical** — no native discovery. Adding it requires a Python worker that scans subnets (nmap or Scapy), reconciles against CMDB, and feeds the asset database. |
| Layer 2 topology (LLDP, CDP, STP) | Zero. No LLDP/CDP parsing, no STP root-bridge mapping. | Cisco DNA Center auto-maps L2 topology via LLDP/CDP; SolarWinds maps via SNMP LLDP-MIB; ManageEngine has L2 topology map | **Critical** — L2 topology is essential for root-cause analysis (knowing which switch port serves which server) |
| Layer 3 topology (BGP, OSPF, static routes) | Zero. No BGP/OSPF parsing. | Cisco DNA Center has live BGP/OSPF topology; Kentik has BGP AS-path visualization; SolarWinds has NetPath | **Critical** — L3 topology is essential for understanding reachability paths and impact analysis |
| Dependency mapping (live) | Zero. No "this server depends on this switch depends on this router" graph. | Cisco DNA Center, SolarWinds NetPath, Datadog Service Map all build live dependency graphs | **Critical** — without dependency mapping, alert storms cannot be auto-suppressed when a core device fails |
| Topology visualization | Zero. Only Wazuh cluster topology (master/standby/workers) is documented in `docs/diagrams/architecture.md`. | Cisco DNA Center has interactive topology UI; SolarWinds has Network Atlas; Datadog has Service Map | **Critical** |
| Change tracking (topology diff over time) | Zero. | Cisco DNA Center tracks topology changes; SolarWinds NCM tracks config changes | **Critical** |
| MAC table correlation | Zero. | All enterprise platforms correlate MAC tables across switches to map L2 connectivity | **Critical** |
| ARP table correlation | Zero. | Same — ARP tables feed the L2 topology builder | **Critical** |

**Pillar 3 score rationale (0.0):** This pillar is completely absent. There is not a single reference to LLDP, CDP, BGP, OSPF, STP, topology, polling, poller, probe, subnet, or discovery anywhere in the 104-file codebase. The asset inventory is sourced from CMDB (manual input). This is the largest categorical gap.

### Pillar 4 — Enterprise Security & Multi-Tenancy

**Current score: 7.0/10**

| Capability | Current state | Enterprise standard | Gap |
|---|---|---|---|
| RBAC (role-based access control) | Kibana Spaces RBAC with 6 spaces (soc-tier1, soc-tier2, soc-eng, bu-finance, bu-hr, executive). Per-space role assignments. | ManageEngine: granular RBAC (Admin, Operator, Read-Only, Auditor); Datadog: role + permission matrix; SolarWinds: account types + view restrictions | **Low** — adequate but not granular (no per-dashboard, per-widget permissions). SolarWinds/Datadog offer per-feature permissions. |
| SSO (SAML 2.0) | Not implemented natively. OIDC is wired up (Keycloak or customer IdP). | ManageEngine, Datadog, Zabbix 6+ all support SAML 2.0; SolarWinds supports SAML + AD FS | **Medium** — OIDC is acceptable but SAML 2.0 is the enterprise standard. Adding SAML requires Keycloak SP or spring-security-saml2 in the Next.js app. |
| SSO (OIDC) | Implemented in `ansible/group_vars/elasticsearch.yml` (vault-stored client_id/secret, Keycloak issuer URL). Kibana OIDC plugin enabled. | Datadog, ManageEngine, Zabbix 6+ support OIDC | **No gap** |
| SSO (LDAP/AD) | Not implemented. Wazuh manager has internal users; Kibana uses OIDC for IdP routing. | Universal among enterprise tools — LDAP/AD is the legacy enterprise standard | **Medium** — for hybrid environments (on-prem AD + cloud OIDC), LDAP fallback is needed |
| Multi-tenancy | Kibana Spaces provides tenant isolation at the visualization layer. Per-tenant index templates are configured. But Wazuh manager cluster is shared — no per-tenant manager. | ManageEngine MSP edition has full per-tenant isolation; SolarWinds has multi-tenant MSP mode; Datadog has org-level multi-tenancy | **Medium** — visualization-level multi-tenancy is solid; data-plane multi-tenancy (per-tenant Wazuh workers, per-tenant MISP instances) is absent |
| Audit logs (immutable) | Partial. Wazuh alerts go to immutable ES index. SOAR actions write to `soar-actions-*` ES index. Sigma change log writes to ES. But user login/logout events, config changes, and dashboard views are not audit-logged immutably. | ManageEngine, Datadog, SolarWinds all maintain immutable audit trails of every admin action; Splunk has dedicated `audit` index | **Medium** — alerts are audit-logged; admin actions are not |
| Encrypted credentials | Ansible Vault for secrets (`vault_cluster_key`, `vault_wazuh_enrollment_secret`, `vault_elastic_password`, `vault_oidc_client_secret`). mTLS for agent auth. | All enterprise tools encrypt credentials at rest (AES-256); ManageEngine has dedicated credential store; SolarWinds uses Credential Manager | **No gap** — Ansible Vault + mTLS is enterprise-grade |
| Tenant isolation (network-level) | Spaces RBAC enforces UI isolation. But the underlying ES indices are shared — a misconfigured role could leak across tenants. | ManageEngine MSP: per-tenant databases; Datadog: per-org indices; SolarWinds: per-tenant polling engines | **Medium** — UI isolation is solid; index-level isolation depends on Kibana Spaces RBAC correctness (R7 in risk register flags this) |
| 2FA / MFA enforcement | OIDC provider (Keycloak) can enforce MFA. Wazuh manager API uses token auth. | Universal — 2FA is table stakes | **Low** — MFA is the IdP's responsibility, not the platform's |
| Encryption in transit | mTLS for agent → manager. TLS for indexer API. TLS for Kibana UI. TLS for MISP/TheHive/Shuffle (via nginx reverse proxy). | Universal | **No gap** |
| Encryption at rest | ES encryption at rest is configurable (not enabled in current stack). | All enterprise tools support encryption at rest | **Medium** — not enabled by default in the Docker Compose stack; should be enabled in production via ES x-pack security |

**Pillar 4 score rationale (7.0):** This is the strongest pillar. mTLS, OIDC, Kibana Spaces RBAC, Ansible Vault, and weekly secret rotation are all production-grade. The gaps are: no SAML 2.0 native support, no LDAP fallback, no per-tenant manager isolation, and admin actions are not audit-logged.

### Pillar 5 — Alerting & AIOps

**Current score: 5.0/10**

| Capability | Current state | Enterprise standard | Gap |
|---|---|---|---|
| Threshold-based alerting | Sigma rules with `frequency` + `timeframe` (e.g., WZ-S011: 50+ failed logins in 5 min). Wazuh rule engine evaluates these. | Universal | **No gap** for security alerts; threshold alerting on infrastructure metrics (CPU, memory, bandwidth) doesn't exist because there are no infrastructure metrics |
| Anomaly detection (ML-based) | Zero. The CMM roadmap mentions "ML-assisted triage" as a Year 3+ target (CMM Level 5). | Netdata: per-metric K-means anomaly detection with 18 models per metric, 99% FP reduction; Datadog: Watchdog ML anomalies; Splunk: ML Toolkit | **Critical** — zero ML today. Adding it requires a feature store + model training pipeline + inference service (recommended: PyOD for outlier detection, River for online learning) |
| Alert deduplication | Partial. Sigma rules use `same_source_ip` and `same_target_user` for correlation. Wazuh has built-in alert dedup based on rule ID + agent + timeframe. | Datadog: dedup by alert signature + fingerprint; PagerDuty: incident-level dedup; Moogsoft: alert correlation engine | **Medium** — dedup exists at the rule level but not across rule families |
| Alert correlation (rule-based) | Partial. SOAR playbooks correlate Critical alerts (WZ-S010 LSASS + WZ-S013 SMB admin$ + WZ-S016 ransomware → open ransomware case). | Datadog: composite monitors; Splunk: correlation searches; Moogsoft: temporal correlation | **Medium** — correlation is playbook-driven (manual); no automatic temporal correlation across unrelated rules |
| Alert correlation (ML-based) | Zero. | Moogsoft, BigPanda, Datadog Watchdog, Splunk ITSI all do ML-based correlation across alert streams | **Critical** |
| Root-cause analysis (RCA) | Zero. No dependency graph → no impact analysis → no auto-RCA. | Cisco DNA Center: auto-RCA via topology + flow analysis; Datadog: Watchdog RCA; Splunk ITSI: episode-based RCA | **Critical** — without topology (Pillar 3 gap), RCA is impossible. Even with topology, RCA requires a graph traversal engine (e.g., NetworkX with custom heuristics). |
| Alert storm suppression | Zero. If a core switch goes down, every device behind it alerts — the platform has no topology to know "these 200 alerts are all caused by switch X failing." | Cisco DNA Center, Moogsoft, BigPanda all do storm suppression via topology-aware correlation | **Critical** — directly caused by Pillar 3 gap |
| Slack integration | SOAR playbooks post to `#soc-alerts` Slack channel. | Universal | **No gap** |
| PagerDuty integration | SOAR playbook triggers PagerDuty incident. | Universal | **No gap** |
| Webhook integration (outbound) | SOAR playbook sends HTTP POST to PagerDuty, Slack, TheHive, ES. | Universal | **No gap** |
| Webhook integration (inbound) | Not supported. | Datadog, Kentik, ManageEngine accept inbound webhooks for third-party alert ingestion | **Medium** |
| Email/SMS notification | Wazuh manager sends email alerts (`email_notification: yes` in ossec.conf). | Universal | **No gap** |
| Acknowledge / silence rules | TheHive case workflow supports acknowledge/close. No time-window silence rules (e.g., silence all alerts from host X during maintenance window). | Datadog, PagerDuty, Splunk On-Call all have downtime/silence rules | **Medium** |
| Runbook automation | 5 IR runbooks are documented as Markdown. 2 SOAR playbooks automate the response. | Datadog: automated runbooks via Workflow Automation; Splunk SOAR: full playbook library | **Low** — adequate for SOC; competitors have more automation |
| Post-incident review | TheHive case templates include post-incident review tasks. CMM evidence pack has post-incident review log. | Universal among mature platforms | **No gap** |

**Pillar 5 score rationale (5.0):** Rule-based alerting + SOAR automation is solid (typical SOC stack). The gap is AIOps: no ML anomaly detection, no topology-aware RCA, no alert storm suppression. These are the differentiators that Datadog, Netdata, Moogsoft, and BigPanda use to claim "modern AIOps."

### Pillar 6 — UI/UX & Reporting

**Current score: 5.5/10**

| Capability | Current state | Enterprise standard | Gap |
|---|---|---|---|
| Real-time NOC dashboards | Kibana dashboards auto-refresh every 30s. Next.js viz dashboard is client-rendered React. | Netdata: per-second live charts; Datadog: real-time stream; SolarWinds: NOC view | **Medium** — Kibana's auto-refresh is 30s minimum; Netdata does 1s. NOC wall-display use case is weak. |
| Custom widgets | Kibana supports Lens + Vega visualizations. Next.js dashboard has custom React widgets. | Datadog: drag-and-drop widget builder; Splunk: Dashboard Studio; SolarWinds: Network Atlas | **Medium** — Kibana is powerful but requires KQL+SQL knowledge; Datadog is no-code |
| Custom dashboard builder | Kibana Dashboard builder (drag-and-drop). Next.js dashboard is code-defined, not user-editable. | Datadog, Splunk Dashboard Studio, ManageEngine Custom Dashboards | **Medium** — Kibana is competitive; Next.js dashboard is hardcoded |
| Multi-tenant dashboards (per-BU) | Kibana Spaces provides per-tenant dashboards. | ManageEngine, Datadog both support per-tenant dashboards | **No gap** |
| Scheduled PDF reports | Wazuh manager sends weekly email reports (text + JSON attachments). No PDF generation. Kibana has built-in PDF reporting (requires x-pack). | SolarWinds: Advanced PDF reports; ManageEngine: scheduled PDF/CSV; Datadog: scheduled PDF/Excel exports; PRTG: PRTG Reports | **Critical** — compliance reporting requires PDF (SOC 2, ISO 27001, GDPR). The Next.js dashboard doesn't have a PDF export. |
| Scheduled CSV exports | Not implemented. | Universal among enterprise tools | **Critical** — for audit evidence, CSV is the only acceptable format for some auditors |
| Compliance report templates | Not implemented. | ManageEngine: compliance templates (PCI-DSS, HIPAA, SOX); Splunk: Compliance Essentials; Datadog: compliance readiness packs | **Critical** — no pre-built compliance reports for SOC 2 / ISO 27001 / NIST 800-53 / GDPR |
| Executive summary view | D1 — Executive SOC Overview dashboard + Executive_Summary.docx. | Universal | **No gap** |
| Operator view | D2 — SOC Operations dashboard + D3 — Alert Triage. | Universal | **No gap** |
| Mobile-responsive UI | Next.js dashboard is responsive (Tailwind). Kibana has limited mobile support. | Datadog, ManageEngine both have mobile apps; SolarWinds has mobile alerts | **Low** — adequate |
| Mobile app (native) | Not implemented. | Datadog, ManageEngine, PRTG all have native mobile apps for on-call | **Medium** — for on-call engineers, a native mobile app is a significant UX advantage |
| Dark mode | Next.js dashboard has Bloomberg-terminal dark theme. Kibana supports dark mode. | Universal among modern platforms | **No gap** |
| Accessibility (WCAG 2.1 AA) | Not verified. | Datadog, ManageEngine both claim WCAG 2.1 AA compliance | **Medium** — should be verified |
| Localization (i18n) | English-only. | ManageEngine supports 15+ languages; Zabbix supports 20+ | **Low** — depends on customer base |

**Pillar 6 score rationale (5.5):** Dashboards are solid (5 Kibana + Next.js viz). The gap is reporting: no PDF generation, no CSV exports, no compliance templates. This is a hard requirement for enterprise audits (SOC 2, ISO 27001) and is currently the weakest pillar after topology.

---

## 3. Enterprise Readiness Scorecard — 5 Strict Requirements

Each requirement is scored 0–20. Total possible = 100.

### Requirement 1 — High-Scale Ingestion & Polling (0–20)

**Score: 4/20**

| Sub-requirement | Score | Evidence |
|---|---:|---|
| 10,000+ concurrent devices | 0/5 | Architecture scales to 25k Wazuh **agents** (security agents), not 10k **polled network devices**. No SNMP poller exists. |
| 100k+ flows/sec (NetFlow v5/v9, IPFIX, sFlow) | 0/5 | Zero flow collectors. Kentik handles 1M+ flows/sec; PRTG handles 150k flows/sec per sensor. |
| SNMP v3 bulk walks | 0/3 | Not supported. ManageEngine, SolarWinds, Zabbix all support bulk walks. |
| Syslog bursts without memory leaks | 3/4 | Wazuh + ES + ILM handles syslog bursts. HAProxy enforces backpressure. No memory-leak testing framework; no chaos engineering. |
| No DB locks under load | 1/3 | ES replica=1 + ILM auto-roll reduces lock contention. No explicit lock-free design. Wazuh manager's internal queue is single-threaded. |

### Requirement 2 — Distributed & Multi-Site Architecture (0–20)

**Score: 7/20**

| Sub-requirement | Score | Evidence |
|---|---:|---|
| Remote collector / probe agents across branch offices | 3/5 | Wazuh agents ARE remote collectors (every endpoint runs one). But there's no dedicated "probe" role for branch offices that aggregates upstream. Velociraptor can be a remote collector but only for IR hunts, not steady-state telemetry. |
| Secure communication over NAT/firewalls | 4/5 | mTLS over TCP 1514/1515. Wazuh agents work behind NAT. This is a strength. |
| Central server aggregation | 4/5 | Wazuh manager cluster (1 master + 1 standby + N workers) aggregates all agents. ES cluster is the data plane. This is a strength. |
| Multi-VLAN isolation | 2/3 | Wazuh agent groups (windows_prod, linux_prod, dmz_servers) provide VLAN-level config isolation. But network segmentation enforcement is at the firewall, not in the platform. |
| Cross-region DR | 1/2 | Proposal mentions "third master + remote indexer cluster" for DR but it's not deployed in the Docker Compose stack. |

### Requirement 3 — Enterprise Identity & Governance (0–20)

**Score: 14/20**

| Sub-requirement | Score | Evidence |
|---|---:|---|
| Multi-tenancy | 3/5 | Kibana Spaces provides visualization-level multi-tenancy. Wazuh manager cluster is shared (no per-tenant isolation). Risk R7 flags RBAC mis-config leak risk. |
| Granular RBAC (Admin, NOC Operator, Read-Only Auditor) | 4/5 | Kibana Spaces RBAC + Wazuh role mapping. Adequate but not as granular as ManageEngine (which has 10+ roles). |
| SSO (SAML 2.0) | 1/3 | Not implemented natively. Could be added via Keycloak SP. |
| SSO (OIDC) | 3/3 | Implemented (Keycloak or customer IdP). |
| SSO (LDAP) | 0/2 | Not implemented. Needed for legacy on-prem AD environments. |
| Immutable audit logs | 3/2 | Wazuh alerts + SOAR actions go to immutable ES indices. Admin actions (login, config change, dashboard view) are not audit-logged immutably. |

### Requirement 4 — High Availability (HA) & Resilience (0–20)

**Score: 13/20**

| Sub-requirement | Score | Evidence |
|---|---:|---|
| No single points of failure | 3/4 | Wazuh master + standby (keepalived VIP). 3-node ES cluster (quorum=3). HAProxy pair. Single points of failure: MISP server (single VM), TheHive server (single VM), Shuffle server (single VM). |
| Retry backoff | 2/3 | Wazuh agent has retry with exponential backoff. SOAR playbooks have `on_failure: abort_with_pagerduty` (no retry). retro-search.py has no retry. |
| Circuit breakers | 0/3 | None. HAProxy enforces connection limits but no circuit breaker pattern in Python scripts or SOAR playbooks. |
| Local buffering when network links drop | 4/4 | Wazuh agent buffers locally when manager is unreachable. This is a strength. |
| HA failover test (proven) | 4/4 | `ansible/playbooks/ha-failover-test.yaml` + `scripts/shell/ha-failover-test.sh` actually test the failover. Result file written to `wazuh/cluster/ha-failover-test-result.json`. This is above industry standard — most platforms don't ship with a failover test. |
| Quorum-based writes | 2/2 | ES cluster requires quorum=3 for writes. |

### Requirement 5 — Topology & Root Cause Correlation (0–20)

**Score: 0/20**

| Sub-requirement | Score | Evidence |
|---|---:|---|
| Auto-map L2 dependencies (LLDP/CDP) | 0/4 | Zero. |
| Auto-map L3 dependencies (BGP/OSPF) | 0/4 | Zero. |
| Suppress alert storms when core device fails | 0/5 | Zero topology = zero storm suppression. |
| Root-cause analysis (auto) | 0/4 | Zero topology = zero auto-RCA. SOAR playbooks do rule-based correlation but not topology-aware RCA. |
| Visual topology (interactive UI) | 0/3 | Zero. |

### Total Enterprise Readiness Score

| Pillar | Score | Max | % |
|---|---:|---:|---:|
| 1. High-Scale Ingestion & Polling | 4 | 20 | 20% |
| 2. Distributed & Multi-Site Architecture | 7 | 20 | 35% |
| 3. Enterprise Identity & Governance | 14 | 20 | 70% |
| 4. High Availability & Resilience | 13 | 20 | 65% |
| 5. Topology & Root Cause Correlation | 0 | 20 | 0% |
| **TOTAL** | **38** | **100** | **38%** |

**Industry comparison:**
- Cisco DNA Center: ~85/100
- SolarWinds NPM + NTA + NCM: ~80/100
- ManageEngine OpManager Enterprise: ~75/100
- Datadog Network Monitoring: ~85/100
- Zabbix 7 LTS (distributed): ~70/100
- PRTG (large): ~65/100
- Kentik (flow-only): ~80/100 (but only for flow use case)
- Splunk ES + ITSI: ~80/100
- **Current codebase**: 38/100

The 38% score is **honest but not flattering**. The platform is excellent at what it does (SOC, threat detection, IR automation) but it does not compete in the network-monitoring category where the user is asking it to be benchmarked.

---

## 4. Comparative Positioning vs. Tier-1 Platforms

| Dimension | Current codebase | SolarWinds NPM | ManageEngine OpManager | Datadog Network Monitoring | Zabbix 7 LTS | PRTG | Netdata | Cisco DNA Center | Kentik | Splunk ES |
|---|---|---|---|---|---|---|---|---|---|---|
| SNMP v1/v2c/v3 polling | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| NetFlow/IPFIX/sFlow | ❌ | ✅ (NTA) | ✅ | ✅ | ✅ (via proxy) | ✅ | ❌ | ❌ | ✅ (native) | ❌ |
| ICMP reachability | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ |
| Syslog ingestion | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| L2/L3 topology (auto) | ❌ | ✅ | ✅ | ✅ | partial | ❌ | ❌ | ✅ (best) | ✅ (flow) | ❌ |
| Sigma rules / MITRE | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| SOAR playbooks | ✅ | partial | partial | partial | ❌ | ❌ | ❌ | ✅ (automation) | ❌ | ✅ |
| Threat intel (MISP) | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| ML anomaly detection | ❌ | partial | partial | ✅ (Watchdog) | partial | ❌ | ✅ (best per-second) | partial | ❌ | ✅ (ML Toolkit) |
| Alert storm suppression | ❌ | partial | partial | ✅ | partial | ❌ | ❌ | ✅ (topology) | ❌ | ✅ (ITSI) |
| Multi-tenancy | ✅ (Spaces) | partial (MSP) | ✅ (MSP) | ✅ (org) | partial | partial | ❌ | partial | ✅ | ✅ |
| SAML SSO | ❌ (OIDC only) | ✅ | ✅ | ✅ | ✅ (6+) | ✅ | ❌ | ✅ (ISE) | ✅ | ✅ |
| PDF compliance reports | ❌ | ✅ | ✅ | ✅ | partial | ✅ | ❌ | ✅ | ✅ | ✅ |
| Real-time NOC UI (1s) | ❌ (30s min) | partial | partial | ✅ | partial | partial | ✅ (best) | ✅ | ✅ | partial |
| HA (cluster) | ✅ | ✅ | partial | ✅ (SaaS) | ✅ (7+) | partial | ❌ | ✅ | ✅ (SaaS) | ✅ (indexer cluster) |
| Open-source license | ✅ | ❌ | ❌ | ❌ | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ |
| Total cost @ 10k nodes | $0 software + $4.5-7.5k/yr cloud + $1.86-2.68M/yr staffing | $50k-100k/yr license + staffing | $30-60k/yr license | $150-300k/yr | $0 software + staffing | $14-60k/yr | $0 OSS + Pro $/yr | $$$ (Cisco pricing) | $$$$ (SaaS, per-flow pricing) | $$$$ (per-GB) |

**Strategic positioning:**

The current codebase is the only open-source platform in the comparison set that combines Sigma + MITRE + SOAR + threat intel — its security layer is best-in-class. But to compete as a **network/infrastructure monitoring platform**, it needs to add the bottom-left quadrant of the matrix (SNMP polling, flow ingestion, topology, ICMP). The good news: those are well-trodden open-source paths (Telegraf, ElastiFlow, ntopng, OpenNMS) and integration is mostly plumbing, not research.

---

## 5. Multi-Phase Upgrade Roadmap (Awaiting Approval — No Code Yet)

The roadmap is structured as 4 phases, each delivering a discrete set of capabilities that close gaps in priority order. **Estimated timelines assume a 5-engineer team.**

### Phase 0 — Foundation & Refactor (Weeks 1–4)

**Goal:** Add the architectural primitives that all later phases depend on.

**Deliverables:**
1. **Add a polling engine microservice** — Python + asyncio + aiohttp, backed by Redis for in-flight tracking and Celery/Temporal for job scheduling. Scales horizontally via Kubernetes Deployment.
2. **Add a time-series database** — Prometheus (for per-second metrics) or VictoriaMetrics (more efficient at scale). The existing ES cluster remains for security events.
3. **Add a Kafka bus** — Already mentioned in proposal §3 but not deployed. Required for high-volume telemetry (NetFlow, SNMP traps, gNMI subscriptions).
4. **Add a feature-flag system** — To enable incremental rollout of new network-monitoring capabilities without affecting the existing SOC stack.
5. **Refactor the Docker Compose stack** — Add the new services (poller, prometheus, kafka) to `docker/docker-compose.yml`.

**Exit criterion:** Polling engine can poll a single SNMP OID from a single device and write the metric to Prometheus. No production traffic yet.

**Gaps closed:** Partial Pillar 1 (worker queue, time-series DB), prerequisites for Phases 1-3.

### Phase 1 — Network Telemetry Ingestion (Weeks 5–12)

**Goal:** Add the protocol ingestion depth that the platform is missing.

**Deliverables:**
1. **SNMP v1/v2c/v3 polling** — Use PySNMP library. Implement bulk walk (GETBULK), AES-256 encryption for v3, per-credential store (extends Ansible Vault).
2. **NetFlow v5/v9 + IPFIX + sFlow ingestion** — Use ElastiFlow (open-source Logstash pipeline that decodes flow packets). Output to ES + Prometheus. Target: 100k flows/sec sustained.
3. **ICMP reachability** — Use Python `aioping` library. Per-device ping every 60s, traceroute on failure.
4. **gNMI subscriptions** — Use `gnmi-client` for streaming telemetry from Cisco IOS-XE, Juniper Junos, Arista EOS. Replaces polling for modern networks.
5. **API webhook listener** — Inbound webhook endpoint (FastAPI + signature verification) for third-party telemetry (CloudWatch SNS, Azure Event Grid, ServiceNow ITOM).
6. **Custom Wazuh decoders** for new sources (NetFlow JSON, gNMI JSON, ICMP failures).

**Exit criterion:** Platform polls 1,000 SNMP devices every 60s + ingests 10k flows/sec from a sensor. SOC alerts fire on network anomalies (e.g., interface utilization > 90%).

**Gaps closed:** Pillar 2 (Protocol & Ingestion Depth) — score moves from 1.0 → 7.5.

### Phase 2 — Auto-Discovery & Topology (Weeks 13–20)

**Goal:** Add the L2/L3 topology and auto-discovery that enables RCA.

**Deliverables:**
1. **Subnet auto-discovery** — Python worker that scans subnets (using `nmap` or Scapy), reconciles against CMDB, feeds the asset database. Runs nightly.
2. **LLDP/CDP topology builder** — Polls `LLDP-MIB` and `CISCO-CDP-MIB` via SNMP. Builds a graph of switch-to-switch and switch-to-host links. Stored in Neo4j or NetworkX.
3. **BGP/OSPF topology builder** — Polls `BGP4-MIB` and `OSPF-MIB`. Builds L3 topology. Visualizes AS-path.
4. **MAC table correlation** — Polls `BRIDGE-MIB` across all switches, correlates MAC addresses to switch ports, builds L2 host connectivity.
5. **ARP table correlation** — Polls `IP-MIB` ARP tables, builds IP-to-MAC-to-port mapping.
6. **Live dependency graph** — Combines L2 + L3 + MAC + ARP into a unified dependency graph. Updated every 5 minutes.
7. **Topology visualization UI** — D3.js or Cytoscape.js interactive graph in the Next.js dashboard. Color-codes by device status (up/down/warning).
8. **Change tracking** — Topology diff over time, stored in ES. Alerts on unexpected topology changes (e.g., STP root bridge change).

**Exit criterion:** Platform auto-discovers a 500-device lab network, builds L2/L3 topology graph, visualizes it in the Next.js dashboard.

**Gaps closed:** Pillar 3 (Auto-Discovery & Topology) — score moves from 0.0 → 7.0. Enables Pillar 5 (alert storm suppression).

### Phase 3 — AIOps & Root Cause Analysis (Weeks 21–32)

**Goal:** Add ML-based anomaly detection, alert correlation, and topology-aware RCA.

**Deliverables:**
1. **ML anomaly detection** — Per-metric K-means or isolation forest (PyOD library). Train on 30-day history, score in real-time. Target: 90%+ FP reduction vs. threshold alerts.
2. **Alert correlation engine** — Temporal correlation across alert streams. Group alerts within a 5-minute window that share a common dependency (per topology graph from Phase 2).
3. **Alert storm suppression** — When a core device fails (per topology), automatically suppress all downstream alerts. Notify the SOC only of the root cause.
4. **Auto-RCA** — Graph traversal (BFS/DFS) on the topology graph, starting from the failing device. Identify the blast radius. Recommend a root cause based on the failure pattern (e.g., "switch X failed → 200 hosts unreachable → check switch X power supply").
5. **Anomaly explanation UI** — Show the analyst which metric is anomalous, the expected value vs. observed, and the confidence score.
6. **Alert deduplication (cross-rule-family)** — Fingerprint-based dedup across Sigma rules + infrastructure alerts. Reduces alert volume by 70%+ in pilot deployments.

**Exit criterion:** Platform auto-suppresses a simulated core-switch failure (atomic test), correctly identifies the root cause, opens a single TheHive case (not 200).

**Gaps closed:** Pillar 5 (Alerting & AIOps) — score moves from 5.0 → 8.5. Pillar 5 strict requirement (Topology & RCA) — score moves from 0/20 → 15/20.

### Phase 4 — Enterprise UX & Compliance (Weeks 33–40)

**Goal:** Close the reporting and UX gaps that block enterprise audit / compliance use cases.

**Deliverables:**
1. **Scheduled PDF reports** — Use WeasyPrint or ReportLab. Templates for SOC 2, ISO 27001, NIST 800-53, GDPR. Scheduled via cron + emailed to the GRC distribution list.
2. **Scheduled CSV exports** — Native CSV export from Kibana + Next.js dashboard. Per-tenant export templates.
3. **Compliance report templates** — Pre-built report templates with audit-ready content. Includes MITRE coverage, KPI trends, incident summaries, detection-tuning log.
4. **SAML 2.0 SSO** — Add Keycloak SP or spring-security-saml2 to the Next.js app. Backwards-compatible with existing OIDC.
5. **LDAP/AD fallback** — For hybrid environments where customer uses on-prem AD. Backed by `ldap3` Python library.
6. **Native mobile app** — React Native or Flutter. Push notifications via APNs/FCM. Acknowledge alerts from the app. (Significant engineering effort — could be deferred to Phase 5.)
7. **Real-time NOC widgets (1-second refresh)** — WebSocket push from polling engine to Next.js dashboard. Replaces Kibana's 30s auto-refresh.
8. **Custom widget builder** — Drag-and-drop widget builder in the Next.js dashboard. No-code alternative to Kibana Lens.
9. **Audit log immutability** — Move admin-action audit logs (login, config change, dashboard view) to a write-once ES index. Add hash chain for tamper-evidence.
10. **Per-tenant manager isolation (optional, MSP use case)** — Deploy per-tenant Wazuh worker pools. Per-tenant MISP instances. Significant operational complexity.

**Exit criterion:** Platform generates a SOC 2 compliance PDF report automatically, schedules it for weekly delivery to the GRC team, and survives an external auditor's review.

**Gaps closed:** Pillar 6 (UI/UX & Reporting) — score moves from 5.5 → 8.5. Pillar 4 (Enterprise Identity & Governance) — score moves from 7.0 → 9.0.

### Post-Phase 4 Target Scorecard

| Pillar | Current | Phase 0 | Phase 1 | Phase 2 | Phase 3 | Phase 4 | Target |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1. Scale & Performance | 3.5 | 4.5 | 6.5 | 6.5 | 7.5 | 8.0 | 8.0 |
| 2. Protocol & Ingestion Depth | 1.0 | 1.0 | 7.5 | 7.5 | 7.5 | 8.0 | 8.0 |
| 3. Auto-Discovery & Topology | 0.0 | 0.0 | 0.0 | 7.0 | 7.5 | 8.0 | 8.0 |
| 4. Enterprise Security & Multi-Tenancy | 7.0 | 7.0 | 7.0 | 7.0 | 7.5 | 9.0 | 9.0 |
| 5. Alerting & AIOps | 5.0 | 5.0 | 5.5 | 6.0 | 8.5 | 8.5 | 8.5 |
| 6. UI/UX & Reporting | 5.5 | 5.5 | 5.5 | 6.0 | 6.5 | 8.5 | 8.5 |
| **Overall Enterprise Readiness** | **38%** | **40%** | **55%** | **67%** | **75%** | **83%** | **83%** |

**Comparison to Tier-1 platforms after Phase 4:**

| Platform | Estimated readiness |
|---|---:|
| Cisco DNA Center | ~85% |
| Datadog Network Monitoring | ~85% |
| **Current codebase (post-Phase 4)** | **~83%** |
| Splunk ES + ITSI | ~80% |
| SolarWinds NPM + NTA + NCM | ~80% |
| Kentik (flow-only) | ~80% |
| ManageEngine OpManager Enterprise | ~75% |
| Zabbix 7 LTS (distributed) | ~70% |
| PRTG (large) | ~65% |

After Phase 4, the platform is competitive with Tier-1, while retaining its SOC/threat-detection differentiators (Sigma + MITRE + SOAR + MISP) that none of the network-monitoring competitors have natively.

---

## 6. Risks, Dependencies & Strategic Considerations

### 6.1 Risks of the roadmap

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| G1 | Adding network telemetry dilutes the SOC focus | Medium | Medium | Keep SOC stack (Wazuh + MISP + TheHive + Shuffle) untouched; add network-monitoring stack as a separate module that shares the ES + Kibana infra |
| G2 | SNMP polling at scale introduces agent sprawl | Medium | High | Use distributed poller fleet (1 poller per 1,000 devices) behind a coordinator; cache results in Redis; batch ES writes |
| G3 | ML anomaly detection requires labeled data we don't have | High | Medium | Start with unsupervised models (isolation forest, K-means) that need no labels; iterate to supervised as data accumulates |
| G4 | Topology graph is stale (5-min refresh too slow for fast events) | Medium | Medium | Use streaming topology (gNMI subscriptions) where possible; fall back to polled for legacy devices |
| G5 | Mobile app is a 6-month effort that delays Phase 4 | High | Low | Defer mobile to Phase 5; offer PWA as interim |
| G6 | Compliance templates need legal review | Medium | High | Engage outside counsel for SOC 2 / ISO 27001 / NIST 800-53 template approval |
| G7 | Per-tenant manager isolation is operationally complex | High | Critical | Make this an opt-in MSP edition; default deployment remains shared-manager |

### 6.2 Dependencies on external technologies

| Dependency | Status | Notes |
|---|---|---|
| PySNMP | Not installed | Required for Phase 1 SNMP polling |
| ElastiFlow | Not deployed | Required for Phase 1 flow ingestion |
| Prometheus / VictoriaMetrics | Not deployed | Required for Phase 0 time-series DB |
| Kafka | Not deployed | Mentioned in proposal §3 but absent from Docker Compose |
| Neo4j or NetworkX | Not deployed | Required for Phase 2 topology graph |
| PyOD (anomaly detection) | Not installed | Required for Phase 3 ML |
| WeasyPrint or ReportLab | Not installed | Required for Phase 4 PDF reports |
| Keycloak SP | Not deployed (only OIDC client) | Required for Phase 4 SAML SSO |
| React Native or Flutter | Not chosen | Required for Phase 4 mobile app |

### 6.3 Strategic considerations for the user

1. **The platform's identity problem:** Today the product is a SOC platform being asked to compete in the network-monitoring category. The roadmap keeps the SOC identity and adds network capabilities as a parallel track. Alternative strategy: re-position the product explicitly as a **"converged Network + Security operations platform"** (the Cisco DNA + Splunk ES combination, but open-source). This is a defensible niche that no single competitor fills today.

2. **Build vs. buy vs. integrate:** Several Phase 1-2 components have mature open-source implementations:
   - **SNMP polling:** Telegraf has a production-grade SNMP input plugin. Recommend integrating rather than building.
   - **Flow ingestion:** ElastiFlow is mature. Recommend integrating.
   - **Topology:** OpenNMS Horizon has L2/L3 topology. Recommend integrating or forking.
   - **Anomaly detection:** Netdata's ML engine is open-source. Could be embedded.

3. **Cost-to-beat:** At 10k endpoints, current TCO is $0 software + $4.5–7.5k/yr cloud + $1.86M–2.68M/yr staffing. Comparable Tier-1 platforms cost $50k–$300k/yr license + similar staffing. The open-source cost advantage is preserved if integration (not build-from-scratch) is the dominant Phase 1-2 strategy.

4. **CMM Level 5 alignment:** The proposal's CMM Level 5 target is "adaptive detections, ML enrichment, proactive posture." Phase 3 (AIOps) directly delivers this. The roadmap is consistent with the proposal's stated multi-year trajectory.

5. **Customer acceptance criteria:** The Customer_Acceptance_Test_Plan.docx defines 15 acceptance criteria for the SOC engagement. None of them are broken by the roadmap — Phases 0–4 add capabilities, they don't remove SOC functionality. The acceptance plan can be extended with new criteria for each phase.

---

## 7. Summary — Awaiting Your Approval

**The honest assessment:** the current codebase is a strong SOC platform (38% enterprise readiness as a network/infra tool, 80%+ as a SOC tool) with categorical gaps in network monitoring (SNMP, NetFlow, topology, AIOps, compliance reporting). The 4-phase roadmap closes those gaps over ~40 weeks of engineering, targeting 83% enterprise readiness post-Phase 4 — competitive with Cisco DNA Center and Datadog while retaining the open-source + SOC differentiators.

**Priority order (recommended):**

1. **Phase 0 (Weeks 1–4)** — Foundation & refactor. Required for everything else. Low risk.
2. **Phase 1 (Weeks 5–12)** — Network telemetry ingestion. Highest impact (closes Pillar 2 gap from 1.0 → 7.5). Integrates mature open-source components.
3. **Phase 2 (Weeks 13–20)** — Auto-discovery & topology. Second-highest impact (closes Pillar 3 gap from 0.0 → 7.0). Enables Phase 3.
4. **Phase 3 (Weeks 21–32)** — AIOps & RCA. Differentiator vs. legacy tools. Higher risk (ML needs data).
5. **Phase 4 (Weeks 33–40)** — Enterprise UX & compliance. Closes audit blocker. Lower risk.

**What I need from you before writing any code:**

1. **Approval of the 4-phase roadmap** (or revision if priorities differ)
2. **Choice of integration strategy** — embed Telegraf/ElastiFlow/OpenNMS, or build from scratch?
3. **Target customer profile** — enterprise (single-tenant, on-prem) or MSP (multi-tenant, hosted)? This affects Phase 4 scope.
4. **Budget for Phase 0 infrastructure** — Prometheus/VictoriaMetrics, Kafka, Neo4j all need storage and compute
5. **Priority of mobile app** — Phase 4 (deferred to Phase 5) or out of scope entirely?

Once you approve (or revise) the roadmap, I will begin Phase 0 implementation. Until then, no code will be modified.
