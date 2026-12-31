# docs/diagrams/architecture.md — Five-tier reference architecture (Mermaid source)

> Source of truth for the SOC architecture diagram. Render via any Mermaid viewer
> (GitHub renders it natively in `.md` files; or paste into https://mermaid.live).

## 1. Five-Tier Reference Architecture

```mermaid
flowchart TB
    subgraph T0["Tier 0 — Data Sources"]
        direction LR
        Win["Windows Endpoints<br/>Wazuh agent + Sysmon<br/>WEF EIDs: 4624 4625 4688 1 3 8 11 22"]
        Lin["Linux Servers<br/>Wazuh agent + auditd<br/>CIS rules + journald"]
        Net["Network Sensors<br/>Suricata + Zeek<br/>at Internet egress + east-west"]
        FW["Firewalls<br/>Palo Alto + Fortinet + Cisco<br/>syslog THREAT/TRAFFIC/URL"]
        Cloud["Cloud Telemetry<br/>AWS CloudTrail + GuardDuty<br/>Azure AD Sign-in + M365 Defender"]
        EDR["Velociraptor EDR Fleet<br/>IR-time hunts across 25k endpoints"]
    end

    subgraph T1["Tier 1 — Ingestion"]
        direction LR
        LB["HAProxy L4 LB<br/>VIP wazuh-vip.internal"]
        K["Kafka Topic Bus<br/>when EPS > 5,000"]
        FB["Fluent Bit / rsyslog<br/>→ Logstash"]
    end

    subgraph T2["Tier 2 — Detection"]
        direction LR
        WM["Wazuh Manager Cluster<br/>1 master + 1 standby + 4 workers<br/>keepalived VIP failover < 60s"]
        Rule["Rule Engine<br/>Sigma-converted Wazuh XML<br/>20 production rules (WZ-S001..S020)"]
        Intel["Intel Manager<br/>MISP + OTX + CISA STIX/TAXII<br/>scored 0-100"]
    end

    subgraph T3["Tier 3 — Storage"]
        direction LR
        ES["Elasticsearch 8.x<br/>3-node cluster, replica=1<br/>quorum=3, snapshots to S3"]
        ILM["ILM Policy<br/>hot 0-7d → warm 7-30d<br/>→ cold 30-90d → archive 90-365d"]
        Kib["Kibana + nginx SSO<br/>Multi-tenant Spaces<br/>D1-D5 production dashboards"]
    end

    subgraph T4["Tier 4 — Response"]
        direction LR
        TH["TheHive Case Mgmt<br/>5 IR templates<br/>ransomware/ATO/lateral/cred/cloud"]
        SH["Shuffle SOAR<br/>2 production playbooks<br/>auto-isolate + AD-disable"]
        CX["Cortex Analyzers<br/>VirusTotal / MISP / AD<br/>1-click enrichment"]
    end

    T0 --> T1
    T1 --> T2
    T2 --> T3
    T3 --> T4
    T4 -.->|feedback loop| T2
```

## 2. Wazuh HA Cluster Topology

```mermaid
flowchart TB
    subgraph Agents["Wazuh Agent Fleet (10,000 endpoints)"]
        A1["Win endpoints<br/>windows_prod group"]
        A2["Linux servers<br/>linux_prod group"]
        A3["DMZ hosts<br/>dmz_servers group"]
    end

    subgraph VIP["Keepalived VIP — wazuh-vip.internal (10.10.20.50)"]
        LB1["HAProxy #1 — MASTER priority 150"]
        LB2["HAProxy #2 — BACKUP priority 100"]
    end

    subgraph Master["Master Pair (active-passive)"]
        M1["wazuh-master-01<br/>active mode"]
        M2["wazuh-standby-01<br/>hot standby"]
    end

    subgraph Workers["Worker Fleet (1 per 2,500 endpoints)"]
        W1["wazuh-worker-01"]
        W2["wazuh-worker-02"]
        W3["wazuh-worker-03"]
        W4["wazuh-worker-04"]
    end

    subgraph Indexer["3-Node Elasticsearch Cluster (quorum=3)"]
        E1["es-node-01<br/>master + data_hot"]
        E2["es-node-02<br/>master + data_warm"]
        E3["es-node-03<br/>master + data_cold"]
    end

    DR["DR Site<br/>remote indexer cluster<br/>consumes daily snapshots"]

    Agents -->|TCP 1514 + mTLS| VIP
    VIP --> M1
    M1 -.->|heartbeat| M2
    M1 --> W1 & W2 & W3 & W4
    W1 & W2 & W3 & W4 -->|indexer API + mTLS| Indexer
    Indexer -.->|snapshot daily 02:00| DR
```

## 3. SOAR Workflow — Auto-Isolate Host

```mermaid
sequenceDiagram
    autonumber
    participant A as Wazuh Alert<br/>(rules 100109, 100112,<br/>100115, 100116)
    participant S as Shuffle SOAR
    participant W as Wazuh Active Response
    participant M as MISP
    participant TH as TheHive
    participant PD as PagerDuty
    participant SL as Slack #soc-alerts

    A->>S: Trigger: Critical alert fired
    S->>S: Extract alert context<br/>(agent_id, rule_id, MITRE, src_user)
    S->>W: Execute host-isolate AR command
    W-->>S: AR executed, host isolated
    S->>M: Query MISP for src_ip enrichment
    M-->>S: MISP score + tags
    S->>TH: Create case from ransomware-template
    TH-->>S: Case ID returned
    S->>PD: Trigger PagerDuty incident
    PD-->>S: Incident acknowledged
    S->>SL: Post to #soc-alerts
    SL-->>S: Posted

    Note over S: Success metric:<br/>MTTD-fire-to-isolated < 5 min
```

## 4. Threat Intelligence Pipeline

```mermaid
flowchart LR
    subgraph Ingest["Stage 1 — Ingest"]
        M[MISP Community]
        O[AlienVault OTX]
        C[CISA STIX/TAXII]
        VT[VirusTotal API]
        IR[Customer IR Team<br/>internal submissions]
        HA[Honey-Attacker Decoys]
    end

    subgraph Normalize["Stage 2 — Normalize & Score"]
        S21[STIX 2.1 Objects]
        S22[Scoring Function<br/>weighted geometric mean<br/>0-100 score]
        S23[Score Components:<br/>- feed_reliability 30%<br/>- indicator_age 20%<br/>- sighting_count 20%<br/>- TLP class 15%<br/>- source_diversity 15%]
    end

    subgraph Match["Stage 3 — Match & Respond"]
        RT[Real-time Match<br/>Wazuh Intel Manager<br/>vs live events]
        RS[Retro-search<br/>nightly 02:00<br/>vs last 90 days]
    end

    subgraph Auto["Auto Actions by Score"]
        A0[0-50: hunt queries only]
        A50[50-70: tag alert for triage]
        A70[70-90: auto-create<br/>TheHive case + Jira]
        A90[90-95: auto-trigger SOAR<br/>isolate or disable-user]
        A95[95-100: auto-block<br/>at firewall + SOAR]
    end

    Ingest --> Normalize
    Normalize --> Match
    Match --> Auto
```

## 5. CMM Maturity Roadmap (Year 1 → Year 3+)

```mermaid
gantt
    title SOC Capability Maturity — Multi-year Roadmap
    dateFormat YYYY-MM-DD
    axisFormat %Y

    section Week 1-4 Build
    Distributed SIEM Cluster (HA)         :done, w1, 2026-11-02, 7d
    Multi-source telemetry pipeline       :done, w2, after w1, 7d
    20 Sigma rules + MITRE mapping        :done, w3, after w2, 7d
    KPI dashboards + CMM L3 sign-off      :done, w4, after w3, 7d

    section Year 1 (CMM L2 → L3)
    Steady-state SOC ops                  :2026-12-01, 365d
    Quarterly tuning sprints              :2026-12-01, 365d
    Atomic Red Team quarterly validation   :2026-12-01, 365d

    section Year 2-3 (CMM L3 → L4)
    Continuous tuning + red team          :2027-11-01, 730d
    Quarterly hunt cadence                 :2027-11-01, 730d
    ML-assisted triage pilot               :2028-06-01, 365d

    section Year 3+ (CMM L4 → L5)
    Adaptive detections + ML enrichment   :2029-11-01, 1095d
    Threat-led hunt cadence                :2029-11-01, 1095d
```
