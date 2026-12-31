# Phase 2 Specification — Auto-Discovery & Topology

**Phase:** 2 of 4 (per `GAP_ANALYSIS.md` roadmap)
**Goal:** Close Pillar 3 gap (currently 0.0/10) by adding subnet auto-discovery, L2/L3 topology mapping, MAC/ARP correlation, live dependency graph, and change tracking.
**Duration estimate:** 8 weeks (Weeks 13–20)
**Backward compatibility:** Mandatory — Phase 1 ingestion pipeline + existing SOC stack remain operational.

---

## 1. Problem Statement

Phase 1 added the ingestion pipeline but **no topology data flows through it**. The platform cannot answer:

- "Which switch port serves the billing server?"
- "What depends on core-switch-01?" (for alert storm suppression)
- "Did the topology change in the last 24 hours?" (for change audit)
- "What's the blast radius if edge-router-02 fails?" (for RCA)

Without topology, alert storm suppression (Pillar 5 strict requirement #5, currently 0/20) is impossible. The AI Root Cause Assistant (Phase 3 differentiator) has no graph to traverse.

Phase 2 builds the topology layer that Phase 3 depends on.

---

## 2. Architecture

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                          DISCOVERY WORKER (every 5 min)                       │
│                                                                              │
│  ┌────────────────────┐  ┌────────────────────┐  ┌────────────────────────┐ │
│  │ Subnet Scanner      │  │ SNMP Poller        │  │ CMDB Reconciler       │ │
│  │ (nmap ping sweep    │  │ (LLDP/CDP/Bridge/  │  │ (compare discovered   │ │
│  │  + ARP walk)        │  │  ARP/BGP/OSPF MIBs)│  │  devices vs CMDB)     │ │
│  └─────────┬──────────┘  └─────────┬──────────┘  └───────────┬────────────┘ │
│            │                       │                        │               │
│            ▼                       ▼                        ▼               │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ Topology Graph Builder (NetworkX)                                    │    │
│  │  - L2 edges: LLDP/CDP neighbor links + MAC table → port assignment   │    │
│  │  - L3 edges: BGP peerings + OSPF adjacencies + static routes         │    │
│  │  - IP↔MAC↔port mapping from ARP + Bridge tables                      │    │
│  │  - Dependency edges: server → switch port → switch → uplink → router │    │
│  └─────────┬───────────────────────────────────────────────────────────┘    │
│            │                                                                  │
│            ▼                                                                  │
│  ┌─────────────────────────────────────────────────────────────────────┐    │
│  │ Change Detector (snapshot diff)                                     │    │
│  │  - Compute hash of every (device, link) tuple                       │    │
│  │  - Compare against previous snapshot                                │    │
│  │  - Emit ADD/REMOVE/CHANGE events to audit log + ES index            │    │
│  └─────────┬───────────────────────────────────────────────────────────┘    │
└────────────┼─────────────────────────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          POSTGRES / TIMESCALEDB                               │
│                                                                              │
│  devices                  device_inventory           topology_snapshots     │
│  - id (PK)                - device_id (FK)             - snapshot_id (PK)   │
│  - hostname               - ip_address                 - taken_at           │
│  - ip_address             - mac_address                 - device_count       │
│  - device_type            - vendor (OUI)                - link_count         │
│  - first_seen             - model                       - hash               │
│  - last_seen              - sys_descr                                          │
│                            - location                                          │
│                                                                              │
│  topology_links           topology_changes            topology_graph        │
│  - src_device_id (FK)    - change_id (PK)             - snapshot_id (FK)   │
│  - dst_device_id (FK)    - snapshot_id (FK)           - graph_json (jsonb) │
│  - src_port              - change_type (ADD/REMOVE)                          │
│  - dst_port              - device_id                                     │
│  - link_type (L2/L3)    - link_id                                       │
│  - protocol (LLDP/CDP/  - detected_at                                  │
│    BGP/OSPF/ARP)       - details (jsonb)                                │
│  - first_seen                                                           │
│  - last_seen                                                            │
└─────────────────────────────────────────────────────────────────────────────────┘
             │
             ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│                          TOPOLOGY GATEWAY (FastAPI)                           │
│                                                                              │
│  GET  /v1/topology/graph        — full graph (JSON + Cytoscape format)        │
│  GET  /v1/topology/devices      — list devices (filter by site/type)         │
│  GET  /v1/topology/device/{id}  — device detail + neighbors                  │
│  GET  /v1/topology/paths        — shortest path between 2 devices             │
│  GET  /v1/topology/blast-radius — devices affected if device X fails         │
│  GET  /v1/topology/changes      — recent topology changes                    │
│  GET  /v1/topology/snapshots    — historical snapshots                        │
└─────────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. SNMP MIB Coverage

### 3.1 L2 topology MIBs

| MIB | OID | Purpose |
|---|---|---|
| `LLDP-MIB::lldpRemTable` | `1.0.8802.1.1.2.1.4.1` | Remote device chassis ID + port ID per local port (standard LLDP) |
| `CISCO-CDP-MIB::cdpCacheTable` | `1.3.6.1.4.1.9.9.23.1.2.1.1` | Cisco-proprietary neighbor discovery (fallback when LLDP absent) |
| `BRIDGE-MIB::dot1dTpFdbTable` | `1.3.6.1.2.1.17.4.3` | MAC forwarding table → maps MAC → switch port |
| `BRIDGE-MIB::dot1dBasePortIfIndex` | `1.3.6.1.2.1.17.1.4.1` | Bridge port → ifIndex mapping (links BRIDGE-MIB to IF-MIB) |
| `IF-MIB::ifTable` | `1.3.6.1.2.1.2.2` | Interface name (ifDescr), alias (ifAlias), speed, operational status |
| `SNMPv2-MIB::sysDescr` | `1.3.6.1.2.1.1.1` | Vendor / OS identification |
| `SNMPv2-MIB::sysObjectID` | `1.3.6.1.2.1.1.2` | Vendor OUI for device classification |
| `ENTITY-MIB::entPhysicalTable` | `1.3.6.1.2.1.47.1.1.1` | Hardware model + serial (where supported) |

### 3.2 L3 topology MIBs

| MIB | OID | Purpose |
|---|---|---|
| `BGP4-MIB::bgpPeerTable` | `1.3.6.1.2.1.15.3` | BGP peerings (remote AS, remote IP, state) |
| `OSPF-MIB::ospfNbrTable` | `1.3.6.1.2.1.14.10.1` | OSPF adjacencies (neighbor router ID, IP, state) |
| `IP-MIB::ipNetToPhysicalTable` | `1.3.6.1.2.1.4.35` | ARP cache (IP → MAC mapping) |
| `IP-FORWARD-MIB::inetCidrRouteTable` | `1.3.6.1.2.1.4.24.7` | Routing table (next-hop, prefix, metric) |

### 3.3 SNMP v1/v2c/v3 support

- **v2c** (Phase 2 default): community-string auth. Adequate for isolated monitoring VLANs.
- **v3 authPriv** (Phase 2 stretch goal): AES-256 encryption. Required for production deployments where SNMP traverses shared networks.

Phase 2 ships v2c support via PySNMP. v3 is plumbed through the same code path with a credentials dict.

---

## 4. Subnet Auto-Discovery

### 4.1 Procedure

1. **Configuration:** Operator defines subnet list in `discovery/config/subnets.yaml`:
   ```yaml
   subnets:
     - cidr: 10.20.10.0/24
       site_id: hq-datacenter
       scan_interval: 300s  # 5 min
     - cidr: 10.30.40.0/24
       site_id: branch-tokyo
       scan_interval: 600s  # 10 min
   ```

2. **Ping sweep:** Worker uses `nmap -sn` (no port scan) to find live hosts in each CIDR.

3. **SNMP probe:** For each live host, worker attempts SNMP v2c `sysDescr` GET against the configured community string. If the host responds, it's a network device.

4. **OUI lookup:** Worker derives vendor from MAC address OUI (first 3 octets) via the IEEE OUI database (cached locally, refreshed weekly).

5. **Classification:** Worker classifies device as router/switch/firewall/server/iot/unknown based on:
   - `sysDescr` keywords (Cisco, Juniper, Arista, Linux, Windows)
   - `sysObjectID` enterprise OID
   - Presence of routing MIBs (router), bridge MIBs (switch), neither (server/IoT)

6. **CMDB reconciliation:** Newly discovered devices are compared against the CMDB export. Mismatches trigger alerts:
   - Discovered but not in CMDB → rogue device
   - In CMDB but not discovered → offline / decommissioned

### 4.2 Schedule

- Subnet scan: every 5 minutes (default) or 10 minutes (large subnets)
- SNMP walk: every 5 minutes (per-device, batched)
- Topology rebuild: every 5 minutes (after all walks complete)
- Snapshot diff: every 5 minutes (immediately after rebuild)

---

## 5. Topology Graph Model

### 5.1 Nodes (devices)

Every network device is a graph node with attributes:

```python
@dataclass
class DeviceNode:
    id: str                    # stable UUID (derived from MAC or hostname)
    hostname: str              # from reverse DNS or sysName
    ip_address: str            # primary management IP
    mac_address: str | None    # from ARP table or sysObjectID
    device_type: str           # router | switch | firewall | server | iot | unknown
    vendor: str                # from OUI or sysDescr
    model: str | None
    site_id: str               # which site this device belongs to
    snmp_community: str        # for ongoing polling
    first_seen: datetime
    last_seen: datetime
```

### 5.2 Edges (links)

Every L2 or L3 link is a graph edge:

```python
@dataclass
class TopologyLink:
    src_device_id: str
    dst_device_id: str
    src_port: str | None       # ifIndex name on src side (e.g., "GigabitEthernet0/1")
    dst_port: str | None       # ifIndex name on dst side
    link_type: str             # "L2" or "L3"
    protocol: str              # "LLDP" | "CDP" | "BGP" | "OSPF" | "ARP" | "STATIC"
    metric: int | None         # routing metric (for L3)
    state: str                 # "up" | "down" | "admin-down"
    first_seen: datetime
    last_seen: datetime
```

### 5.3 Graph algorithms

| Algorithm | Library | Purpose |
|---|---|---|
| Shortest path (BFS) | NetworkX `shortest_path` | Find path between 2 devices (for RCA) |
| Connected components | NetworkX `connected_components` | Find isolated subnets |
| Betweenness centrality | NetworkX `betweenness_centrality` | Identify critical chokepoints (single points of failure) |
| All simple paths | NetworkX `all_simple_paths` | Find redundant paths (for resilience analysis) |
| Subgraph (blast radius) | NetworkX `dfs_tree` | Find all devices reachable from a failed device |

### 5.4 Graph storage

Two storage modes:

1. **Relational (default):** `topology_links` table with src/dst columns + `topology_graph` JSON snapshot every 5 min. Query via SQL with recursive CTE for path queries.
2. **Graph DB (optional, Phase 2 stretch):** Neo4j for true graph queries. Only for customers with > 5,000 devices where recursive CTE becomes slow.

Phase 2 ships relational storage. Neo4j adapter is stubbed for Phase 3+.

---

## 6. Change Tracking

### 6.1 Snapshot procedure

Every 5 minutes, the topology worker:

1. Builds the current graph (in-memory NetworkX)
2. Computes a canonical hash: `SHA256(sorted([(src, dst, src_port, dst_port, link_type, protocol) for each edge]))`
3. Compares against the previous snapshot's hash
4. If hashes differ → emit changes

### 6.2 Change types

| Change type | Trigger | Alert? |
|---|---|---|
| `DEVICE_ADD` | New device discovered | Yes (medium) |
| `DEVICE_REMOVE` | Device missing for > 15 min | Yes (medium) |
| `LINK_ADD` | New L2/L3 link discovered | Yes (low) |
| `LINK_REMOVE` | Existing link disappeared | Yes (high — possible outage) |
| `LINK_STATE_CHANGE` | Link transitioned up→down or down→up | Yes (high) |
| `DEVICE_TYPE_CHANGE` | Device reclassified (rare) | No |
| `STP_ROOT_CHANGE` | STP root bridge changed | Yes (critical — possible loop) |

### 6.3 Audit trail

Every change is written to:
- `topology_changes` table (TimescaleDB hypertable, 365-day retention)
- Elasticsearch `topology-changes-*` index (for cross-correlation with security alerts)
- `audit_log` table (hash-chained, tamper-evident)

---

## 7. API Endpoints

### 7.1 Topology query endpoints

| Endpoint | Method | Purpose |
|---|---|---|
| `/v1/topology/graph` | GET | Full graph in Cytoscape.js JSON format (for the Next.js dashboard) |
| `/v1/topology/graph` | GET | With `?format=dot` for Graphviz DOT format |
| `/v1/topology/devices` | GET | List devices (filter by `site_id`, `device_type`, `vendor`) |
| `/v1/topology/devices/{device_id}` | GET | Device detail + immediate neighbors |
| `/v1/topology/paths?src={id}&dst={id}` | GET | Shortest path between 2 devices (returns ordered list of hops) |
| `/v1/topology/blast-radius/{device_id}` | GET | All devices affected if this device fails (DFS subgraph) |
| `/v1/topology/changes` | GET | Recent topology changes (filter by `since`, `change_type`, `severity`) |
| `/v1/topology/snapshots` | GET | Historical snapshots (paginate) |
| `/v1/topology/health` | GET | Discovery worker status + last successful snapshot |

### 7.2 Auth

All endpoints require the same JWT auth as Phase 1's ingestion endpoints (scope: `topology:read`).

---

## 8. Backward Compatibility

### 8.1 Phase 1 impact

Phase 2 reuses Phase 1's infrastructure:
- Same FastAPI gateway (extends with new routes)
- Same TimescaleDB (new tables in same database)
- Same Redis Streams (for change events)
- Same JWT auth (extends scope set)

No Phase 1 code is modified — only extended.

### 8.2 Existing SOC stack impact

Zero. The discovery worker polls network devices via SNMP; it does not touch Wazuh, Elasticsearch, Kibana, MISP, TheHive, or Shuffle.

### 8.3 Verification

After Phase 2 implementation:
1. All 95 Phase 1 + existing tests must still pass
2. New Phase 2 tests must pass
3. Topology endpoints must respond on the running gateway
4. Discovery worker must produce a valid topology snapshot from a mock device

---

## 9. New Dependencies

| Dependency | Version | Purpose |
|---|---|---|
| `pysnmp` | 6.0+ | SNMP v1/v2c/v3 polling (HLAPI) |
| `networkx` | 3.4+ | Graph algorithms |
| `python-nmap` | 0.7+ | nmap wrapper for subnet scanning |
| `nmap` (system) | 7.94+ | Required by python-nmap |
| `mac-vendor-lookup` | 0.1.14+ | OUI vendor lookup (alternative: bundled IEEE OUI list) |

All pure-Python except `nmap` (system binary, available in most distros).

---

## 10. Out of Scope for Phase 2

Deferred to later phases:
- gNMI streaming topology (Phase 3 — gNMI subscriptions replace polling)
- ML-based topology anomaly detection (Phase 3)
- Interactive topology UI in Next.js (Phase 4 — backend API ready in Phase 2)
- STP root bridge monitoring (Phase 2.5 — requires STP-BRIDGE-MIB which is vendor-specific)
- Per-tenant topology isolation (Phase 4 — depends on multi-tenancy work)

---

## 11. Implementation Plan

1. Build `discovery/snmp/` — SNMP pollers for all MIBs (LLDP, CDP, BRIDGE, ARP, BGP, OSPF, IF, sysDescr)
2. Build `discovery/subnet_scanner/` — nmap-based ping sweep + SNMP probe + OUI lookup + classification
3. Build `discovery/topology/` — NetworkX graph builder + change detector
4. Build `discovery/cmdb/` — CSV/ServiceNow reconciler
5. Build `discovery/storage/` — TimescaleDB tables + migrations (devices, links, snapshots, changes)
6. Build `discovery/gateway/` — FastAPI routes for topology queries
7. Build `discovery/workers/` — Topology worker (5-min cycle: scan → poll → build → diff → store)
8. Add SQL migrations (4 files)
9. Update `docker-compose.yml` with new `discovery-worker` service
10. Write pytest tests for every module
11. Verify backward compatibility (95 Phase 1 + existing tests must pass)
12. Generate `PHASE2_IMPLEMENTATION_REPORT.md`
