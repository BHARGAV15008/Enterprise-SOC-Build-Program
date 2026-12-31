# Architecture Upgrade — Technical Specification

**Document type:** Technical specification for enterprise upgrade
**Phase covered:** Phase 1 — Core Enterprise Scalability & Data Pipeline
**Date:** November 2026
**Status:** Specification complete; implementation in progress
**Backward compatibility:** Mandatory — existing SOC stack (Wazuh + ES + Kibana + Sigma + SOAR + MISP + TheHive + Shuffle) remains untouched and operational throughout the upgrade

---

## 0. Executive Summary

This document specifies the architectural upgrade that transforms the existing SOC platform into an enterprise-ready **converged Network + Security operations platform**. The upgrade adds four capabilities that the current codebase lacks:

1. **Decoupled ingestion pipeline** — async message queue + worker pool so bursts never drop packets or block the API
2. **Storage & query optimization** — TimescaleDB hypertables + continuous aggregates (rollups) so dashboards load in < 500 ms with millions of records
3. **Remote probe / collector support** — lightweight token-authenticated collectors that push encrypted telemetry from isolated subnets
4. **Resilience patterns** — connection pooling, adaptive timeouts, rate limiting, circuit breakers for unreachable nodes

The upgrade is **additive**: every new service runs alongside the existing Wazuh/Elasticsearch/Kibana stack. The existing 20 Sigma rules, 5 Kibana dashboards, 2 SOAR playbooks, 5 IR runbooks, MITRE coverage (100%), and the full unit/e2e test suite (47 tests passing) continue to work without modification.

---

## 1. Database & Storage Optimization

### 1.1 Problem statement

The current Elasticsearch cluster handles **security events** (Wazuh alerts) well — peak 22k EPS, 90-day searchable window, ILM tiering from hot NVMe to S3 archive. But Elasticsearch is **not** optimized for:

- **High-cardinality time-series metrics** (10k devices × 50 metrics each × 1 Hz polling = 500k data points/sec). ES heap pressure and shard overhead make this uneconomical.
- **Rollup queries** ("average interface utilization for the last 30 days grouped by device"). ES aggregations are 5–20× slower than columnar time-series databases.
- **Flow records** (NetFlow v9 + IPFIX + sFlow at 100k flows/sec). ES indexing cost is too high; flow data needs columnar compression.

### 1.2 Solution: Add TimescaleDB alongside Elasticsearch

We add a **TimescaleDB** (PostgreSQL extension) cluster as the data store for network metrics and flow records. Elasticsearch continues to handle security events. Cross-correlation between the two stores happens at the query layer (the Next.js dashboard issues parallel queries to both).

| Data type | Store | Retention | Rollup policy |
|---|---|---|---|
| Security events (Wazuh alerts) | Elasticsearch (existing) | 90 days hot/warm, 365 days archive | Already configured via `elasticsearch/ilm/soc-tier-policy.json` |
| Network metrics (SNMP, ICMP, gNMI) | **TimescaleDB (new)** | 7 days raw, 30 days 5-min rollup, 365 days hourly rollup | Continuous aggregates (native TimescaleDB feature) |
| Flow records (NetFlow, IPFIX, sFlow) | **TimescaleDB (new)** | 7 days raw, 30 days 1-min rollup, 90 days hourly | Continuous aggregates |
| Topology graph (L2/L3 dependencies) | **TimescaleDB (new)** with `pg_graph` extension | Indefinite (small data volume) | N/A — versioned snapshots |
| Audit logs (admin actions) | Elasticsearch (existing, new `audit-*` index) | 365 days immutable | N/A |

### 1.3 TimescaleDB schema design

Three hypertables, each partitioned by time:

#### 1.3.1 `network_metrics` hypertable

```sql
CREATE TABLE network_metrics (
    time        TIMESTAMPTZ NOT NULL,
    device_id   TEXT NOT NULL,           -- e.g., "core-switch-01.internal"
    site_id     TEXT NOT NULL,           -- e.g., "hq-datacenter" or "branch-tokyo"
    metric_name TEXT NOT NULL,           -- e.g., "interface.eth0.in.bytes"
    metric_type TEXT NOT NULL,           -- 'gauge' | 'counter' | 'rate'
    value       DOUBLE PRECISION NOT NULL,
    labels      JSONB NOT NULL DEFAULT '{}'::jsonb  -- e.g., {"ifIndex": 1, "ifAlias": "uplink"}
);
SELECT create_hypertable('network_metrics', 'time', chunk_time_interval => INTERVAL '1 day');
CREATE INDEX idx_metrics_device_time ON network_metrics (device_id, time DESC);
CREATE INDEX idx_metrics_name_time ON network_metrics (metric_name, time DESC);
CREATE INDEX idx_metrics_site_time ON network_metrics (site_id, time DESC);
-- Compression: 10-20x reduction for time-series data older than 24h
ALTER TABLE network_metrics SET (timescaledb.compress, timescaledb.compress_segmentby = 'device_id,metric_name');
SELECT add_compression_policy('network_metrics', INTERVAL '24 hours');
```

#### 1.3.2 Continuous aggregates (rollups)

```sql
-- 5-minute rollup (kept 30 days)
CREATE MATERIALIZED VIEW metrics_5m
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('5 minutes', time) AS bucket,
    device_id, site_id, metric_name, metric_type,
    AVG(value) AS avg_value,
    MIN(value) AS min_value,
    MAX(value) AS max_value,
    COUNT(*) AS sample_count
FROM network_metrics
GROUP BY bucket, device_id, site_id, metric_name, metric_type;

SELECT add_continuous_aggregate_policy('metrics_5m',
    start_offset => INTERVAL '7 days',
    end_offset   => INTERVAL '5 minutes',
    schedule_interval => INTERVAL '1 minute');
SELECT add_retention_policy('metrics_5m', INTERVAL '30 days');

-- 1-hour rollup (kept 365 days)
CREATE MATERIALIZED VIEW metrics_1h
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 hour', time) AS bucket,
    device_id, site_id, metric_name, metric_type,
    AVG(value) AS avg_value, MIN(value) AS min_value, MAX(value) AS max_value
FROM metrics_5m
GROUP BY bucket, device_id, site_id, metric_name, metric_type;

SELECT add_continuous_aggregate_policy('metrics_1h',
    start_offset => INTERVAL '30 days',
    end_offset   => INTERVAL '1 hour',
    schedule_interval => INTERVAL '5 minutes');
SELECT add_retention_policy('metrics_1h', INTERVAL '365 days');
```

#### 1.3.3 `flow_records` hypertable

```sql
CREATE TABLE flow_records (
    time           TIMESTAMPTZ NOT NULL,
    src_ip         INET NOT NULL,
    dst_ip         INET NOT NULL,
    src_port       INTEGER,
    dst_port       INTEGER,
    protocol       SMALLINT,             -- 6=TCP, 17=UDP, 1=ICMP
    bytes          BIGINT NOT NULL,
    packets        BIGINT NOT NULL,
    src_asn        INTEGER,
    dst_asn        INTEGER,
    application     TEXT,                  -- e.g., "https", "dns", "ssh"
    direction      TEXT,                  -- 'inbound' | 'outbound' | 'internal'
    device_id      TEXT NOT NULL,
    site_id        TEXT NOT NULL
);
SELECT create_hypertable('flow_records', 'time', chunk_time_interval => INTERVAL '1 hour');
CREATE INDEX idx_flows_srcip ON flow_records (src_ip, time DESC);
CREATE INDEX idx_flows_dstip ON flow_records (dst_ip, time DESC);
CREATE INDEX idx_flows_device_time ON flow_records (device_id, time DESC);
ALTER TABLE flow_records SET (timescaledb.compress, timescaledb.compress_segmentby = 'device_id,protocol');
SELECT add_compression_policy('flow_records', INTERVAL '4 hours');
SELECT add_retention_policy('flow_records', INTERVAL '7 days');  -- raw flows kept only 7 days

-- 1-minute flow rollup (kept 30 days) — top-talkers per minute
CREATE MATERIALIZED VIEW flows_1m
WITH (timescaledb.continuous) AS
SELECT
    time_bucket('1 minute', time) AS bucket,
    src_ip, dst_ip, protocol, application, device_id, site_id,
    SUM(bytes) AS total_bytes,
    SUM(packets) AS total_packets
FROM flow_records
GROUP BY bucket, src_ip, dst_ip, protocol, application, device_id, site_id;
SELECT add_retention_policy('flows_1m', INTERVAL '30 days');
```

### 1.4 Query performance targets

| Query | Data volume | Target latency | Strategy |
|---|---|---|---|
| Live dashboard (last 1 hour, 1000 devices) | ~3.6M rows | < 200 ms | Query `network_metrics` (raw, hot chunks in RAM) |
| 24-hour trend (1000 devices, 50 metrics) | ~4.3B rows uncompressed | < 500 ms | Query `metrics_5m` (compressed, 30 days) |
| 30-day trend (single device) | ~130M rows | < 800 ms | Query `metrics_5m` (compressed) |
| 1-year trend (single device) | ~8.7k rows | < 100 ms | Query `metrics_1h` (compressed) |
| Top talkers (last 1 hour) | ~3.6M flow rows | < 300 ms | Query `flows_1m` (1-min rollup) |
| Cross-store: "alerts + metrics for device X in last 24h" | ES + TimescaleDB parallel | < 1 s | Parallel queries, merged at the gateway |

### 1.5 Batch insert strategy

Workers write to TimescaleDB via **batched COPY** (Postgres `COPY FROM STDIN`), not row-by-row INSERT. This is 50–100× faster:

- Batch size: 5,000 rows or 100 ms flush interval, whichever comes first
- Per-worker in-memory buffer (10k rows max)
- Backpressure: if TimescaleDB is slow, the queue grows and the gateway starts rate-limiting inbound
- On failure: batch is re-queued (exactly-once semantics via Redis Streams consumer groups)

### 1.6 Caching layer

| Cache | Backend | TTL | Purpose |
|---|---|---|---|
| Hot metrics (last 1h, top 100 devices) | Redis (new) | 5 s | Real-time NOC dashboard polls every 1 s; cache absorbs read load |
| Device metadata | Redis | 5 min | Poller workers read device configs from cache, not DB |
| Topology snapshot | Redis | 5 min | RCA graph traversal reads from cache |
| Auth tokens (probe → gateway) | Redis | 1 h | Token validation is a hot path |
| Query result cache | Redis | 30 s | Same dashboard query within 30 s hits cache |

---

## 2. Backend Scalability

### 2.1 Problem statement

The current architecture has two scaling limits:

1. **Synchronous ingestion** — Wazuh agents send events to the manager via TCP 1514; the manager indexes synchronously to Elasticsearch. If the indexer is slow, the manager's internal queue fills and events are dropped.
2. **No distributed worker pool** — Sigma rule evaluation, MISP intel lookup, and SOAR playbook execution all run on the Wazuh manager. Adding network polling (SNMP, NetFlow, ICMP) to the manager would overwhelm it.

### 2.2 Solution: Decoupled ingestion + worker pool

We introduce a **message queue** (Redis Streams by default; Kafka adapter available for > 100k msg/sec) and a **worker pool** (asyncio-based Python workers). The gateway accepts inbound telemetry, validates it, and writes to the queue — never to the database directly. Workers consume from the queue, process, and write to TimescaleDB or Elasticsearch.

### 2.3 Architecture diagram

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                          REMOTE SITES / BRANCHES                              │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────────┐                │
│  │ Probe (HQ)      │  │ Probe (Tokyo)   │  │ Probe (Frankfurt)│              │
│  │ - SNMP poll     │  │ - SNMP poll     │  │ - NetFlow collect│              │
│  │ - ICMP ping     │  │ - Syslog tail   │  │ - gNMI subscribe │              │
│  │ - Local buffer  │  │ - Local buffer  │  │ - Local buffer    │              │
│  └────────┬────────┘  └────────┬────────┘  └────────┬─────────┘              │
│           │ HTTPS+JWT          │ HTTPS+JWT          │ HTTPS+JWT              │
└───────────┼─────────────────────┼─────────────────────┼──────────────────────┘
            │                     │                     │
            ▼                     ▼                     ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          INGESTION GATEWAY                                    │
│  ┌──────────────────────────────────────────────────────────────┐            │
│  │ FastAPI app (async, 10k concurrent connections)              │            │
│  │ - /v1/ingest/metrics    (POST, batch up to 5k rows)         │            │
│  │ - /v1/ingest/flows      (POST, batch up to 10k flows)       │            │
│  │ - /v1/ingest/syslog     (POST, batch up to 1k events)       │            │
│  │ - /v1/ingest/topology   (POST, L2/L3 graph updates)         │            │
│  │ - /v1/probe/register    (POST, returns signed JWT)          │            │
│  │ - /v1/health            (GET, liveness probe)                │            │
│  └────────┬─────────────────────────────────────────────────────┘            │
│           │                                                                  │
│  ┌────────▼─────────┐  ┌──────────────────┐  ┌──────────────────────┐       │
│  │ Token Auth       │  │ Rate Limiter     │  │ Circuit Breaker       │       │
│  │ (HMAC JWT, 1h)   │  │ (token bucket)   │  │ (per-target device)   │       │
│  └──────────────────┘  └──────────────────┘  └──────────────────────┘       │
└──────────┬───────────────────────────────────────────────────────────────────┘
           │ Redis Streams (or Kafka)
           │ ┌─────────────┬─────────────┬─────────────┬─────────────┐
           ▼ ▼             ▼             ▼             ▼             ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          WORKER POOL                                          │
│  ┌────────────────┐  ┌────────────────┐  ┌────────────────┐  ┌────────────┐ │
│  │ Poller Worker  │  │ Flow Worker   │  │ Syslog Worker   │  │ Rollup     │ │
│  │ (asyncio,      │  │ (parses       │  │ (decodes,      │  │ Worker     │ │
│  │  SNMP/ICMP     │  │  NetFlow v5/v9│  │  enriches,     │  │ (triggers │ │
│  │  per device)   │  │  /IPFIX/sFlow│  │  writes to ES)  │  │  Timescale│ │
│  │                │  │  + writes to │  │                 │  │  CAGGs)   │ │
│  │                │  │  TimescaleDB)│  │                 │  │            │ │
│  └────────┬───────┘  └────────┬──────┘  └────────┬───────┘  └────────────┘ │
│           │                   │                   │                          │
└───────────┼───────────────────┼───────────────────┼──────────────────────────┘
            ▼                   ▼                   ▼
┌────────────────────┐  ┌────────────────────┐  ┌────────────────────────────┐
│ TimescaleDB        │  │ TimescaleDB        │  │ Elasticsearch (existing)   │
│ - network_metrics  │  │ - flow_records     │  │ - wazuh-alerts-*           │
│ - metrics_5m (CAGG)│  │ - flows_1m (CAGG)  │  │ - soar-actions-*           │
│ - metrics_1h (CAGG)│  │                    │  │ - audit-* (new)             │
└────────────────────┘  └────────────────────┘  └────────────────────────────┘
            │                   │                   │
            └───────────┬───────┴───────────────────┘
                        ▼
            ┌────────────────────────────────────┐
            │ Next.js Dashboard (existing)       │
            │ + new network-monitoring pages     │
            │ + parallel queries to ES + TS      │
            └────────────────────────────────────┘
```

### 2.4 Worker pool design

| Worker | Concurrency model | Input queue | Output store | Scale-out |
|---|---|---|---|---|
| Poller Worker | asyncio (1 coroutine per device) | `metrics_pending` stream | TimescaleDB `network_metrics` | Horizontal: add worker pods; each pod handles N devices |
| Flow Worker | asyncio (1 coroutine per UDP listener) | `flows_pending` stream | TimescaleDB `flow_records` | Horizontal: shard by device_id hash |
| Syslog Worker | asyncio (1 coroutine per source) | `syslog_pending` stream | Elasticsearch `wazuh-alerts-*` | Horizontal: shard by source_ip hash |
| Rollup Worker | asyncio (single, scheduled) | TimescaleDB CAGG triggers | TimescaleDB `metrics_5m`, `metrics_1h` | Single instance (TimescaleDB handles the rest) |

### 2.5 Backpressure and burst handling

The queue is the buffer. When the database is slow:

1. Workers consume slower → queue depth grows
2. Gateway monitors queue depth; at 80% capacity, it starts returning HTTP 429 (Too Many Requests) with `Retry-After` header
3. Probes have local disk buffering (SQLite, 100 MB max) — they retry with exponential backoff (1s, 2s, 4s, 8s, max 60s)
4. At 95% queue capacity, the gateway stops accepting new connections and pages the SOC

This guarantees **zero packet loss** under bursts of up to 10× the steady-state rate.

### 2.6 Distributed poller coordination

Multiple poller workers must not poll the same device simultaneously. We use **Redis distributed locks** (`SET NX EX`):

- Each poller acquires a lock on `poll:device:{device_id}` with a 60s TTL before polling
- If the lock is held, the poller skips that device this cycle
- Locks auto-expire if a poller crashes (no stuck devices)
- A coordinator service (the gateway) assigns device → poller mappings via consistent hashing

---

## 3. Differentiator Features (Our Unfair Advantage)

These four features are absent or chargeable extras in legacy tools. They are the **strategic moat** that justifies choosing this platform over SolarWinds, ManageEngine, or Datadog.

### 3.1 AI-powered Natural Language Root Cause Assistant

**What it does:** An on-call engineer types a question in plain English:

> "Why is the billing app slow right now?"

The assistant:

1. Parses the question via an LLM (initially GPT-4-class; later a fine-tuned smaller model)
2. Maps "billing app" → service in the topology graph (Phase 2 dependency, but the assistant degrades gracefully when topology is absent)
3. Issues parallel queries: ES alerts for the service + TimescaleDB metrics for upstream dependencies + flow records for top talkers
4. Returns a **plain-English explanation** with clickable evidence:

> "The billing app (10.20.30.5) is slow because its database server (10.20.30.6) is at 95% CPU (normally 40%). The CPU spike started 8 minutes ago, coinciding with a 20× spike in inbound HTTPS traffic from 203.0.113.42 (a rare ASN, MISP score 78). Three Sigma rules fired on the database server in the same window: WZ-S003 (encoded PowerShell), WZ-S010 (LSASS access by non-Microsoft process). Recommend: isolate 10.20.30.6 via SOAR playbook auto-isolate-host."

**Why competitors can't match this:**
- SolarWinds / ManageEngine have rule-based "what failed" but no natural-language explanation
- Datadog Watchdog explains anomalies but doesn't cross-reference security alerts
- Splunk ITSI has "episode review" but requires SPL knowledge

**Implementation:** LangChain + a small fine-tuned model. Lives in the Next.js dashboard as a chat sidebar. Phase 3 deliverable (after Phase 2 topology is available), but the API contract is defined now.

### 3.2 Zero-config Auto-Discovery

**What it does:** Drop a probe in a subnet. Within 5 minutes, the probe has:

1. Scanned the subnet (via ICMP sweep + ARP table walk)
2. Identified every device (via SNMP sysDescr + MAC OUI lookup)
3. Classified each device (router / switch / server / IoT / unknown)
4. Mapped L2 topology (via LLDP-MIB + BRIDGE-MIB)
5. Started polling the right metrics automatically (no manual sensor creation)

**Why competitors can't match this:**
- SolarWinds Network Sonar Discovery requires pre-configured SNMP credentials and a subnet list
- ManageEngine auto-discovery requires credential profiles per device class
- PRTG auto-discovery creates one sensor per device, not the full L2 topology
- Datadog has no auto-discovery — agents are installed manually per host

**Implementation:** Probe-side discovery (Python + `nmap` + PySNMP). The probe sends a `topology_update` message to the gateway, which writes to TimescaleDB `topology_snapshots` table. Phase 2 deliverable, but the data plane is built in Phase 1.

### 3.3 Predictable All-in-One Licensing

**What it does:** Flat per-node pricing. No per-feature add-ons. No per-GB metering. No separate SKUs for network monitoring vs. security monitoring vs. AIOps.

**Why competitors can't match this:**
- Splunk bills by ingest volume (security events) — customers ration logging
- Datadog bills per host (infrastructure) + per feature (APM, logs, etc.) — bills explode at scale
- SolarWinds has 15+ SKUs (NPM, NCM, NTA, SAM, etc.) — customers buy incrementally
- ManageEngine has 8+ editions — feature parity is opaque

**Implementation:** The platform's `usage_tracker` service counts unique `device_id` values per tenant per day. This count is the only meter. All features (Sigma rules, SOAR playbooks, ML anomaly detection, topology, PDF reports) are included.

### 3.4 Converged Network + Security View

**What it does:** One platform, one login, one dashboard for:

- Network uptime (SNMP polling, ICMP reachability)
- Network performance (interface utilization, flow analysis)
- Security events (Wazuh alerts, Sigma rules, MITRE mapping)
- Threat intelligence (MISP + OTX + CISA)
- Incident response (TheHive cases, SOAR playbooks)
- Compliance reporting (SOC 2, ISO 27001, NIST 800-53)

**Why competitors can't match this:**
- SolarWinds = network only; Splunk = security only; Cisco DNA = network + automation but no SOC
- Datadog = infrastructure + logs but no Sigma/MITRE/SOAR
- Kentik = flow only

**Implementation:** The Next.js dashboard already has 6 sections (D1-D5 + MITRE Coverage). Phase 1 adds a 7th section: **D6 — Network Health** (live SNMP metrics, interface utilization, top talkers). Phase 2 adds D8 — Topology. Phase 3 adds D9 — AI Root Cause Assistant.

---

## 4. Backward Compatibility

### 4.1 Principle: Additive only

The upgrade is **strictly additive**. No existing file is modified in a way that breaks the existing SOC stack. Specifically:

| Existing artifact | Status after Phase 1 | Verification |
|---|---|---|
| `ansible/` (6 playbooks + inventory + group_vars) | Unchanged | Existing tests still pass |
| `sigma/rules/` (20 Sigma rules) | Unchanged | `make sigma-check` still passes (20/20) |
| `wazuh/` (cluster config, decoders, rules, agent groups) | Unchanged | Wazuh manager still starts, agents still enroll |
| `elasticsearch/` (ILM + templates) | Unchanged | Existing ES indices still receive alerts |
| `kibana/` (5 dashboards + index patterns) | Unchanged + 1 new dashboard (D6 Network Health) | Existing dashboards still render |
| `soar/` (2 playbooks + 5 case templates) | Unchanged | SOAR workflows still fire |
| `threat_intel/` (MISP + retro-search) | Unchanged | Retro-search still runs nightly |
| `scripts/` (Python + shell utilities) | Unchanged | MITRE coverage calculator still reports 100% |
| `runbooks/` (5 IR runbooks + operator deployment) | Unchanged + 1 new (probe deployment) | Existing runbooks still valid |
| `docs/` (4 docx + PDFs + diagrams) | Unchanged + ARCHITECTURE_UPGRADE.md + PHASE1_IMPLEMENTATION_REPORT.md | Existing docs still accurate |
| `tests/` (47 existing tests) | Unchanged + new tests for Phase 1 modules | Existing 47 tests still pass |
| `docker/docker-compose.yml` | Extended (new services added, existing services unchanged) | Existing services still start |

### 4.2 New services added (zero modifications to existing)

| New service | Port | Purpose |
|---|---|---|
| `ingestion-gateway` | 8080 | FastAPI ingestion endpoint |
| `redis` | 6379 | Message queue + cache |
| `timescaledb` | 5432 | Time-series database for metrics + flows |
| `poller-worker` | (no port, background) | SNMP/ICMP polling |
| `flow-worker` | (no port, background) | NetFlow/IPFIX/sFlow parsing |
| `syslog-worker` | (no port, background) | Syslog enrichment (writes to existing ES) |
| `rollup-worker` | (no port, background) | Triggers TimescaleDB continuous aggregates |

### 4.3 Verification protocol

After Phase 1 implementation:

1. Run `make validate` → existing 56 validation checks must all PASS
2. Run `make unit-tests` → existing 47 tests must all PASS
3. Run `make e2e` → existing 7 e2e tests must all PASS
4. Run new `make ingestion-tests` → new Phase 1 tests must PASS
5. Start the Docker Compose stack → all existing services (Wazuh, ES, Kibana, MISP, TheHive, Shuffle) must be healthy
6. Verify the Next.js dashboard still loads (HTTP 200) and the 6 existing sections render
7. Verify the new D6 Network Health section renders with live metrics from TimescaleDB

If any of steps 1–6 fail, the upgrade is rolled back.

---

## 5. Phase 1 Detailed Implementation

### 5.1 Module structure

```
ingestion/
├── gateway/
│   ├── main.py              # FastAPI app
│   ├── auth.py              # JWT token validation
│   ├── routes.py            # /v1/ingest/* endpoints
│   ├── rate_limiter.py      # Token bucket (per-IP + global)
│   └── middleware.py        # Circuit breaker integration
├── workers/
│   ├── poller_worker.py     # SNMP + ICMP polling
│   ├── flow_worker.py       # NetFlow/IPFIX/sFlow parsing
│   ├── syslog_worker.py     # Syslog → ES bridge
│   └── rollup_worker.py     # TimescaleDB CAGG trigger
├── collectors/
│   ├── probe.py             # Remote probe (standalone script)
│   ├── probe_config.yaml    # Probe config template
│   └── install.sh           # One-line probe installer
├── queue/
│   ├── base.py              # Abstract queue interface
│   ├── redis_queue.py       # Redis Streams implementation
│   └── kafka_queue.py       # Kafka implementation (stub for now)
├── storage/
│   ├── timescale.py         # TimescaleDB connection + queries
│   ├── batch_writer.py     # Batched COPY (50-100x faster than INSERT)
│   ├── rollup.py            # Rollup policy enforcer
│   └── migrations/
│       ├── 001_create_metrics_schema.sql
│       ├── 002_create_flows_schema.sql
│       ├── 003_create_rollups.sql
│       └── 004_create_indexes.sql
├── resilience/
│   ├── circuit_breaker.py   # Closed → open → half-open
│   ├── rate_limiter.py       # Token bucket
│   ├── connection_pool.py   # asyncpg + aiohttp pools
│   └── timeouts.py          # Adaptive timeouts
├── config/
│   ├── ingestion.yaml        # Main config
│   └── logging.yaml
└── tests/
    ├── test_gateway.py
    ├── test_workers.py
    ├── test_queue.py
    ├── test_storage.py
    ├── test_resilience.py
    ├── test_backward_compat.py
    └── conftest.py
```

### 5.2 Technology choices

| Component | Choice | Rationale |
|---|---|---|
| Gateway | FastAPI 0.115+ | Async, OpenAPI auto-docs, native Pydantic validation |
| Message queue | Redis Streams (default), Kafka (optional) | Redis is simpler for sub-100k msg/sec; Kafka for > 100k. Interface is abstracted. |
| Time-series DB | TimescaleDB 2.16+ (Postgres 16) | Native continuous aggregates, compression, hypertables. SQL interface. |
| Connection pool | asyncpg (Postgres), aiohttp (HTTP) | Async-native, 10k+ concurrent connections |
| Auth | JWT (HS256) with 1h expiry | Stateless, scalable, no DB lookup per request |
| Tests | pytest + pytest-asyncio + httpx | Async test support, FastAPI test client |
| Containerization | Docker Compose (existing) | Extend existing stack, no new orchestration |

### 5.3 Data flow (end-to-end)

1. **Probe** collects SNMP metric from `core-switch-01` (e.g., `ifInOctets.1 = 12345678`)
2. **Probe** batches 100 metrics, POSTs to `https://gateway/v1/ingest/metrics` with JWT
3. **Gateway** validates JWT, checks rate limit (token bucket), validates payload (Pydantic)
4. **Gateway** writes batch to Redis Stream `metrics_pending` (atomic `XADD`)
5. **Gateway** returns HTTP 202 Accepted to probe (no DB write yet)
6. **Poller Worker** reads from `metrics_pending` via consumer group (blocking `XREADGROUP`)
7. **Poller Worker** accumulates 5,000 rows or 100 ms (whichever first)
8. **Poller Worker** uses asyncpg `COPY FROM STDIN` to bulk-insert into TimescaleDB `network_metrics`
9. **TimescaleDB** automatically maintains `metrics_5m` and `metrics_1h` continuous aggregates
10. **Rollup Worker** periodically triggers CAGG refresh policy (every 1 min for 5m, every 5 min for 1h)
11. **Next.js dashboard** queries TimescaleDB `metrics_5m` for the 24h trend → returns in < 500 ms

### 5.4 Resilience patterns (concrete implementations)

#### 5.4.1 Circuit breaker (per target device)

```python
# States: CLOSED (normal) → OPEN (failing) → HALF_OPEN (probing)
# Config: failure_threshold=5, recovery_timeout=60s, half_open_max=1
#
# When CLOSED: requests pass through; failures increment counter
# When failures >= threshold: state → OPEN, start 60s timer
# When OPEN: requests fail fast (no network call); after timer → HALF_OPEN
# When HALF_OPEN: allow 1 probe request; if success → CLOSED, if fail → OPEN
```

#### 5.4.2 Rate limiter (token bucket)

```python
# Per-IP bucket: 100 tokens/sec burst, 10 tokens/sec sustained
# Global bucket: 10,000 tokens/sec burst, 1,000 tokens/sec sustained
# When tokens < 0: return HTTP 429 with Retry-After header
# Tokens refill continuously (not per-second batch)
```

#### 5.4.3 Adaptive timeouts

```python
# Start at 5s for SNMP, 30s for HTTP
# Track rolling 100-request latency
# If p95 < 1s: reduce timeout to 2x p95 (min 1s)
# If p95 > 10s: increase timeout to 2x p95 (max 60s)
# If 3 consecutive timeouts: circuit breaker trips
```

#### 5.4.4 Connection pool

```python
# asyncpg.create_pool(min_size=5, max_size=50, max_inactive=300)
# Pooled connections reused across requests
# Idle connections closed after 5 min
# Pool waits up to 30s for a free connection before failing
```

---

## 6. Risks & Dependencies

### 6.1 New dependencies

| Dependency | Version | Purpose | Install |
|---|---|---|---|
| `fastapi` | 0.115+ | Gateway HTTP server | `pip install fastapi` |
| `uvicorn[standard]` | 0.32+ | ASGI server | `pip install uvicorn[standard]` |
| `redis>=5` | 5.0+ | Message queue + cache | `pip install redis` |
| `asyncpg` | 0.30+ | Postgres async driver | `pip install asyncpg` |
| `pysnmp` | 6.0+ | SNMP v1/v2c/v3 polling | `pip install pysnmp` |
| `pydantic` | 2.9+ | Data validation | `pip install pydantic` (FastAPI dep) |
| `httpx` | 0.27+ | HTTP client for tests | `pip install httpx` |
| `pytest-asyncio` | 0.24+ | Async test support | `pip install pytest-asyncio` |
| `fakeredis` | 2.20+ | Redis mock for tests | `pip install fakeredis` |

### 6.2 Risks

| ID | Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|---|
| P1-R1 | TimescaleDB continuous aggregates lag behind real-time by > 5 min under load | Medium | Medium | Add `refresh_continuous_aggregate` cron; monitor lag in D2 dashboard |
| P1-R2 | Redis Streams consumer group loses messages on worker crash | Low | High | Use consumer groups with pending entries list (PEL); redeliver after 60s |
| P1-R3 | Probe token theft allows rogue telemetry injection | Medium | Critical | JWT short TTL (1h); rotate signing key weekly; bind token to probe IP |
| P1-R4 | Existing SOC stack slows down due to shared Docker resources | Medium | Medium | Dedicate CPU/memory limits per container in docker-compose.yml |
| P1-R5 | TimescaleDB migration breaks existing ES queries | Low | High | New services use different ports (5432 vs 9200); no shared state |
| P1-R6 | Backward compatibility regression | Medium | Critical | Run full existing test suite (47 tests) + e2e (7 tests) after every change |

### 6.3 Out of scope for Phase 1

These are explicitly deferred to later phases:

- SNMP v3 authPriv encryption (Phase 2 — Phase 1 supports v2c only)
- NetFlow v9 template discovery (Phase 2 — Phase 1 supports v5 only)
- gNMI subscriptions (Phase 2)
- L2/L3 topology auto-discovery (Phase 2)
- ML anomaly detection (Phase 3)
- AI Root Cause Assistant (Phase 3)
- PDF compliance reports (Phase 4)
- SAML 2.0 SSO (Phase 4)
- Mobile app (Phase 5)

---

## 7. Phase Selection — Recommendation

The four Phase 1 deliverables are tightly coupled and should be implemented together as a single unit:

1. **Decoupled ingestion pipeline** (queue + workers) — without this, the gateway blocks on DB writes
2. **Storage & query optimization** (TimescaleDB + rollups) — without this, dashboards are slow
3. **Remote probe support** (token auth + local buffering) — without this, enterprises can't deploy in isolated subnets
4. **Resilience patterns** (circuit breaker + rate limiter + connection pool + timeouts) — without this, bursts crash the system

**Recommendation:** Implement all four in Phase 1, as specified above. Do not split into sub-phases — the four are interdependent.

**What I will build:**

1. `ARCHITECTURE_UPGRADE.md` (this document)
2. `ingestion/` module with all 4 components (production-ready Python code)
3. SQL migrations for TimescaleDB (4 files)
4. Updated `docker/docker-compose.yml` with Redis + TimescaleDB + new services
5. pytest tests for every new module
6. Backward compatibility verification (existing 47 tests + 7 e2e tests must still pass)
7. `PHASE1_IMPLEMENTATION_REPORT.md` summarizing what was built and verified

**What I will NOT build (out of scope for Phase 1):**

- Actual SNMP polling against real devices (mocked in tests)
- Actual NetFlow packet capture (mocked in tests)
- The AI Root Cause Assistant (Phase 3)
- Topology auto-discovery (Phase 2)
- PDF compliance reports (Phase 4)

---

## 8. Approval

I am proceeding with **Phase 1 implementation** as specified above. If you want to revise scope (e.g., defer one of the four deliverables), say so before I begin coding. Otherwise, I will start with the resilience module (foundation), then queue, storage, gateway, workers, collectors, tests, and finally the implementation report.
