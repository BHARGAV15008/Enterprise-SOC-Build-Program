# Phase 3 Specification — AIOps & Root Cause Analysis

**Phase:** 3 of 4 (per `GAP_ANALYSIS.md` roadmap)
**Goal:** Close Pillar 5 gap (Alerting & AIOps, currently 5.0/10 → target 8.5) and deliver the headline differentiator: the AI-powered Natural Language Root Cause Assistant.
**Duration estimate:** 12 weeks (Weeks 21–32)
**Backward compatibility:** Mandatory — Phase 1 ingestion + Phase 2 topology + existing SOC stack remain operational.

---

## 1. Problem Statement

Phase 2 added the topology graph but **no intelligence runs on top of it**. The platform cannot:

- Detect anomalies in metric streams (only threshold-based Sigma rules exist)
- Correlate alerts across rule families (each Sigma rule fires independently)
- Suppress alert storms when a core device fails (no topology-aware suppression)
- Explain *why* an incident is happening in plain English (no RCA)

Without AIOps, the SOC analyst is overwhelmed by alert noise and must manually correlate. Phase 3 adds the intelligence layer that makes the platform "smart."

---

## 2. Architecture

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                          AIOPS WORKER POOL                                     │
│                                                                              │
│  ┌────────────────────┐  ┌────────────────────┐  ┌────────────────────────┐ │
│  │ Anomaly Detector    │  │ Correlation Engine │  │ Storm Suppressor       │ │
│  │ (per-metric models) │  │ (temporal + topo)  │  │ (topology-aware)       │ │
│  │                    │  │                    │  │                        │ │
│  │ - Isolation Forest │  │ - 5-min window     │  │ - If core device fails│ │
│  │ - Z-score fallback │  │ - Topology graph   │  │   suppress downstream  │ │
│  │ - Online scoring   │  │ - Blast radius     │  │   alerts              │ │
│  └─────────┬──────────┘  └─────────┬──────────┘  └───────────┬────────────┘ │
│            │                       │                        │               │
│            ▼                       ▼                        ▼               │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ Root Cause Analyzer                                                  │    │
│  │  - Graph traversal (BFS from failing device)                         │    │
│  │  - Blast radius computation (Phase 2 topology)                      │    │
│  │  - Failure pattern matching (rule-based heuristics)                  │    │
│  │  - NL explanation generation (LLM-powered)                          │    │
│  └─────────┬───────────────────────────────────────────────────────────┘    │
│            │                                                                  │
│            ▼                                                                  │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ Alert Deduplicator                                                   │    │
│  │  - Fingerprint-based (rule_id + device + MITRE + metric_hash)       │    │
│  │  - Cross-rule-family (Sigma + infrastructure alerts)                 │    │
│  │  - 70%+ alert volume reduction target                                │    │
│  └─────────────────────────────────────────────────────────────────────┘    │
└──────────────────────────────────────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          AIOPS GATEWAY (FastAPI)                              │
│                                                                              │
│  GET  /v1/aiops/anomalies              — recent anomaly detections           │
│  GET  /v1/aiops/anomalies/{metric_id}  — anomaly history for a metric        │
│  GET  /v1/aiops/correlations           — correlated alert groups              │
│  GET  /v1/aiops/correlations/{group_id}— correlation detail                   │
│  GET  /v1/aiops/rca/{incident_id}      — root cause analysis report          │
│  POST /v1/aiops/rca/ask                — NL root cause assistant             │
│  GET  /v1/aiops/suppressed              — suppressed alerts (storm context)   │
│  GET  /v1/aiops/health                  — AIOps worker status                 │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Component Design

### 3.1 Anomaly Detection (`aiops/anomaly/`)

**Algorithm:** Isolation Forest (PyOD library) per metric, with Z-score fallback when PyOD unavailable.

**Per-metric model lifecycle:**
1. Collect 30 days of historical data (from Phase 1 TimescaleDB `network_metrics`)
2. Train Isolation Forest (100 trees, contamination=0.05)
3. Persist model to `model_store` (joblib serialization, stored in Redis for fast access)
4. Score new metrics in real-time (online scoring, < 1ms per metric)
5. Retrain weekly (or when drift detected via KL divergence > 0.1)

**Anomaly score:** 0.0 (normal) to 1.0 (anomalous). Threshold: > 0.7 = anomaly.

**Fallback:** If PyOD/scikit-learn unavailable, use rolling Z-score (window=100, threshold=3σ). Less accurate but zero dependencies.

### 3.2 Alert Correlation (`aiops/correlation/`)

**Temporal correlation:**
- 5-minute sliding window
- Group alerts that fire within the window AND share a common attribute (device, site, MITRE tactic, source IP)
- Emit a `CorrelationGroup` with all member alerts + a correlation score

**Topology-aware correlation (Phase 2 integration):**
- For each alert, look up the device in the topology graph
- If two alerts fire on devices that are in the same blast radius, they're correlated
- Higher correlation score for devices closer in the graph (hop distance)

**Correlation score formula:**
```
score = (temporal_proximity * 0.3) + (topology_proximity * 0.4) + (attribute_match * 0.3)
```

### 3.3 Alert Storm Suppression (`aiops/suppression/`)

**Trigger:** When a device with high betweenness centrality (Phase 2 critical chokepoint) fails.

**Procedure:**
1. Detect device failure (ICMP unreachable + interface down)
2. Query Phase 2 topology for blast radius
3. Suppress all alerts from devices in the blast radius
4. Emit a single "root cause" alert for the failed device
5. Auto-unsuppress when the device recovers (or after 30 min timeout)

**Suppression rules:**
- Suppress: same blast radius + failure window < 5 min
- Don't suppress: Critical-severity Sigma alerts (WZ-S010 LSASS, WZ-S016 ransomware) — these are always surfaced
- Don't suppress: alerts from devices outside the blast radius

### 3.4 Alert Deduplication (`aiops/dedup/`)

**Fingerprint:** `SHA256(rule_id + device_id + MITRE_technique + metric_hash)`

Where `metric_hash` is the hash of the metric value rounded to the nearest 10% (so similar values dedup together).

**Dedup rules:**
- Same fingerprint within 5 minutes → suppress duplicate, increment count on the original
- Same rule_id + device_id (different metric) within 5 min → group as a "related alert"
- Different rule_id + same device + same MITRE tactic → group as a "tactic cluster"

**Target:** 70%+ alert volume reduction in steady state.

### 3.5 Root Cause Analysis (`aiops/rca/`)

**Procedure (triggered by a Critical alert or correlation group):**
1. Identify the failing device (from the alert's device_id)
2. Query Phase 2 topology for the device's position in the graph
3. BFS traversal upstream (toward the core) to find the root cause
4. Check each upstream device for:
   - Recent anomalies (from the anomaly detector)
   - Recent alerts (from Elasticsearch)
   - Interface status (from SNMP polling)
5. Score each candidate root cause by:
   - Anomaly score (0-1)
   - Topology distance (closer = higher)
   - Temporal proximity (closer to alert time = higher)
6. Generate a natural-language explanation (LLM-powered)

**NL explanation template:**
```
The {affected_device} ({affected_ip}) is experiencing {symptom} because
{root_cause_device} ({root_cause_ip}) is {root_cause_state}.
The {root_cause_metric} on {root_cause_device} is {current_value}
(normally {expected_value}), which started {duration} ago.
{correlated_alerts_count} correlated alerts fired in the same window.
Recommend: {recommended_action}
```

### 3.6 NL Root Cause Assistant (`aiops/rca/`)

**The differentiator:** An on-call engineer types a question in plain English:

> "Why is the billing app slow right now?"

The assistant:
1. Parses the question (LLM extracts: target="billing app", symptom="slow", time="now")
2. Maps "billing app" → device(s) via hostname/IP lookup
3. Queries: ES alerts + TimescaleDB metrics + Phase 2 topology + anomaly scores
4. Generates a plain-English explanation with clickable evidence
5. Returns recommended action

**LLM client:** Pluggable. Supports:
- Real LLM API (when available — uses z-ai-web-dev-sdk)
- Rule-based fallback (template-based, for testing/offline)

---

## 4. Database Schema (migration 005)

```sql
-- Anomaly scores (per-metric, per-timestamp)
CREATE TABLE anomaly_scores (
    time         TIMESTAMPTZ NOT NULL,
    device_id    TEXT NOT NULL,
    metric_name  TEXT NOT NULL,
    score        DOUBLE PRECISION NOT NULL,    -- 0.0 to 1.0
    is_anomaly   BOOLEAN NOT NULL,
    expected     DOUBLE PRECISION,
    observed     DOUBLE PRECISION,
    model_version TEXT
);

-- Correlation groups
CREATE TABLE alert_correlations (
    group_id     TEXT PRIMARY KEY,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    alert_count  INTEGER NOT NULL,
    correlation_score DOUBLE PRECISION NOT NULL,
    root_device  TEXT,
    root_alert_id TEXT,
    member_alerts JSONB NOT NULL,
    status TEXT DEFAULT 'open'  -- open | acknowledged | closed
);

-- RCA reports
CREATE TABLE rca_reports (
    incident_id  TEXT PRIMARY KEY,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    root_cause_device TEXT,
    root_cause_metric TEXT,
    root_cause_score DOUBLE PRECISION,
    blast_radius JSONB,
    explanation  TEXT,
    recommended_action TEXT,
    confidence   DOUBLE PRECISION,
    alert_ids    JSONB
);

-- Suppressed alerts (storm context)
CREATE TABLE suppressed_alerts (
    time         TIMESTAMPTZ NOT NULL,
    alert_id     TEXT NOT NULL,
    device_id    TEXT,
    rule_id      TEXT,
    suppressed_by TEXT NOT NULL,    -- device_id of the failed core device
    suppression_reason TEXT,
    expires_at   TIMESTAMPTZ
);
```

All tables are TimescaleDB hypertables with 30-day retention + compression.

---

## 5. API Endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/v1/aiops/anomalies` | GET | Recent anomaly detections (filter by device, metric, severity) |
| `/v1/aiops/anomalies/{metric_id}` | GET | Anomaly history for a specific metric |
| `/v1/aiops/correlations` | GET | Correlated alert groups (filter by status, root_device) |
| `/v1/aiops/correlations/{group_id}` | GET | Correlation detail with member alerts |
| `/v1/aiops/rca/{incident_id}` | GET | Root cause analysis report |
| `/v1/aiops/rca/ask` | POST | NL root cause assistant (body: `{"question": "..."}`) |
| `/v1/aiops/suppressed` | GET | Suppressed alerts (storm context) |
| `/v1/aiops/health` | GET | AIOps worker status + model freshness |

---

## 6. Backward Compatibility

Phase 3 is **strictly additive**:
- Reuses Phase 1's TimescaleDB (new tables in same database)
- Reuses Phase 2's topology graph (read-only queries)
- Reuses existing Elasticsearch (reads alerts, writes AIOps enrichments)
- No changes to existing Sigma rules, SOAR playbooks, or Kibana dashboards

---

## 7. New Dependencies

| Dependency | Version | Purpose |
|---|---|---|
| `pyod` | 2.0+ | Anomaly detection (Isolation Forest, KNN, etc.) |
| `scikit-learn` | 1.5+ | Required by PyOD |
| `numpy` | 2.0+ | Numerical operations |
| `joblib` | 1.4+ | Model serialization |

Fallback (no extra deps): Z-score-based anomaly detection.
