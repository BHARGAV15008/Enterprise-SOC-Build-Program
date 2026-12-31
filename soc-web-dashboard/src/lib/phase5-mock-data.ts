/* ============================================================================
 * Mock data for Phase 2-5 dashboard pages (topology, AIOps, incidents, etc.)
 * ==========================================================================*/

// ─── D7: Network Topology ──────────────────────────────────────────────────

export interface TopologyNode {
  id: string;
  label: string;
  ip: string;
  type: "router" | "switch" | "firewall" | "server" | "iot";
  vendor: string;
  status: "up" | "down" | "warning";
  snmpResponds: boolean;
  utilization?: number;
}

export interface TopologyEdge {
  id: string;
  source: string;
  target: string;
  protocol: "LLDP" | "CDP" | "BGP" | "OSPF" | "ARP";
  srcPort?: string;
  dstPort?: string;
  state: "up" | "down";
  utilization?: number;
}

export const topologyNodes: TopologyNode[] = [
  { id: "router1", label: "core-router-01", ip: "10.0.0.1", type: "router", vendor: "cisco", status: "up", snmpResponds: true, utilization: 45 },
  { id: "fw1", label: "edge-firewall-01", ip: "10.0.0.4", type: "firewall", vendor: "fortinet", status: "up", snmpResponds: true, utilization: 22 },
  { id: "sw1", label: "core-switch-01", ip: "10.0.0.2", type: "switch", vendor: "cisco", status: "up", snmpResponds: true, utilization: 68 },
  { id: "sw2", label: "core-switch-02", ip: "10.0.0.3", type: "switch", vendor: "cisco", status: "warning", snmpResponds: true, utilization: 92 },
  { id: "srv1", label: "app-server-01", ip: "10.0.0.10", type: "server", vendor: "vmware", status: "up", snmpResponds: false, utilization: 55 },
  { id: "srv2", label: "app-server-02", ip: "10.0.0.11", type: "server", vendor: "vmware", status: "up", snmpResponds: false, utilization: 40 },
  { id: "db1", label: "db-server-01", ip: "10.0.0.20", type: "server", vendor: "vmware", status: "up", snmpResponds: false, utilization: 78 },
  { id: "iot1", label: "printer-floor3", ip: "10.0.0.50", type: "iot", vendor: "unknown", status: "up", snmpResponds: false },
];

export const topologyEdges: TopologyEdge[] = [
  { id: "e1", source: "router1", target: "sw1", protocol: "LLDP", srcPort: "Gi0/0/1", dstPort: "Gi1/0/24", state: "up", utilization: 45 },
  { id: "e2", source: "router1", target: "sw2", protocol: "LLDP", srcPort: "Gi0/0/2", dstPort: "Gi1/0/24", state: "up", utilization: 92 },
  { id: "e3", source: "router1", target: "fw1", protocol: "BGP", state: "up", utilization: 22 },
  { id: "e4", source: "sw1", target: "srv1", protocol: "LLDP", srcPort: "Gi1/0/1", dstPort: "eth0", state: "up", utilization: 55 },
  { id: "e5", source: "sw2", target: "srv2", protocol: "LLDP", srcPort: "Gi1/0/1", dstPort: "eth0", state: "up", utilization: 40 },
  { id: "e6", source: "sw2", target: "db1", protocol: "LLDP", srcPort: "Gi1/0/2", dstPort: "eth0", state: "up", utilization: 78 },
  { id: "e7", source: "sw1", target: "sw2", protocol: "LLDP", srcPort: "Gi1/0/48", dstPort: "Gi1/0/48", state: "up", utilization: 30 },
  { id: "e8", source: "sw1", target: "iot1", protocol: "ARP", srcPort: "Gi1/0/10", state: "up" },
];

export const topologyChanges = [
  { time: "2026-11-18T14:30:00Z", type: "LINK_ADD", device: "sw1", severity: "low", details: "New LLDP link to iot1 (printer-floor3)" },
  { time: "2026-11-18T12:15:00Z", type: "DEVICE_REMOVE", device: "old-printer-01", severity: "medium", details: "Device not seen for 15 minutes" },
  { time: "2026-11-18T08:45:00Z", type: "LINK_STATE_CHANGE", device: "sw2", severity: "high", details: "Link sw2→srv2 transitioned up→down→up (flap)" },
  { time: "2026-11-17T22:00:00Z", type: "DEVICE_ADD", device: "iot1", severity: "low", details: "New device discovered: printer-floor3 (10.0.0.50)" },
];

export const criticalChokepoints = ["router1", "sw1"];

// ─── D8: AIOps Console ─────────────────────────────────────────────────────

export interface AnomalyEvent {
  time: string;
  device: string;
  metric: string;
  score: number;
  expected: number;
  observed: number;
  algorithm: "iforest" | "zscore";
}

export const anomalyEvents: AnomalyEvent[] = [
  { time: "2026-11-18T15:32:00Z", device: "sw2", metric: "interface.eth0.in.bytes", score: 0.92, expected: 500000, observed: 9500000, algorithm: "iforest" },
  { time: "2026-11-18T15:28:00Z", device: "db1", metric: "cpu.usage", score: 0.85, expected: 40, observed: 95, algorithm: "zscore" },
  { time: "2026-11-18T15:15:00Z", device: "sw1", metric: "interface.eth0.out.bytes", score: 0.78, expected: 200000, observed: 850000, algorithm: "iforest" },
  { time: "2026-11-18T14:55:00Z", device: "router1", metric: "bgp.peer.flaps", score: 0.71, expected: 0, observed: 5, algorithm: "zscore" },
  { time: "2026-11-18T14:30:00Z", device: "srv1", metric: "memory.usage", score: 0.65, expected: 60, observed: 88, algorithm: "zscore" },
];

export interface CorrelationGroup {
  groupId: string;
  alertCount: number;
  correlationScore: number;
  rootDevice: string;
  rootAlertId: string;
  status: "open" | "acknowledged" | "closed";
  createdAt: string;
  alerts: { alertId: string; ruleId: string; device: string; severity: string }[];
}

export const correlationGroups: CorrelationGroup[] = [
  {
    groupId: "grp-a1b2",
    alertCount: 5,
    correlationScore: 0.89,
    rootDevice: "sw2",
    rootAlertId: "a-3451",
    status: "open",
    createdAt: "2026-11-18T15:30:00Z",
    alerts: [
      { alertId: "a-3451", ruleId: "WZ-S015", device: "sw2", severity: "high" },
      { alertId: "a-3452", ruleId: "WZ-S018", device: "srv2", severity: "high" },
      { alertId: "a-3453", ruleId: "WZ-S019", device: "sw2", severity: "medium" },
      { alertId: "a-3454", ruleId: "WZ-S001", device: "srv2", severity: "medium" },
      { alertId: "a-3455", ruleId: "WZ-S014", device: "db1", severity: "medium" },
    ],
  },
  {
    groupId: "grp-c3d4",
    alertCount: 3,
    correlationScore: 0.76,
    rootDevice: "router1",
    rootAlertId: "a-3401",
    status: "acknowledged",
    createdAt: "2026-11-18T14:55:00Z",
    alerts: [
      { alertId: "a-3401", ruleId: "WZ-S002", device: "router1", severity: "high" },
      { alertId: "a-3402", ruleId: "WZ-S012", device: "sw1", severity: "low" },
      { alertId: "a-3403", ruleId: "WZ-S012", device: "sw2", severity: "low" },
    ],
  },
];

export const suppressedAlerts = [
  { alertId: "a-3452", ruleId: "WZ-S018", device: "srv2", suppressedBy: "core-switch-02", reason: "Storm suppression: sw2 failure", suppressedAt: "2026-11-18T15:30:00Z" },
  { alertId: "a-3453", ruleId: "WZ-S019", device: "sw2", suppressedBy: "core-switch-02", reason: "Storm suppression: sw2 failure", suppressedAt: "2026-11-18T15:30:00Z" },
  { alertId: "a-3454", ruleId: "WZ-S001", device: "srv2", suppressedBy: "core-switch-02", reason: "Storm suppression: sw2 failure", suppressedAt: "2026-11-18T15:31:00Z" },
];

export const aiopsStats = {
  anomaliesDetected: anomalyEvents.length,
  correlationsOpen: correlationGroups.filter(g => g.status === "open").length,
  alertsSuppressed: suppressedAlerts.length,
  noiseReductionPct: 80.0,
};

// ─── D9: Incident Management ────────────────────────────────────────────────

export interface ParentIncident {
  incidentId: string;
  title: string;
  severity: "critical" | "high" | "medium" | "low";
  status: "open" | "acknowledged" | "investigating" | "resolved" | "closed";
  rootCauseDevice: string;
  symptom: string;
  childAlertCount: number;
  blastRadius: string[];
  createdAt: string;
  acknowledgedBy?: string;
  resolvedBy?: string;
  durationSeconds: number;
}

export const parentIncidents: ParentIncident[] = [
  {
    incidentId: "inc-a1b2c3",
    title: "Root cause: sw2 — Interface utilization anomaly (92%)",
    severity: "high",
    status: "open",
    rootCauseDevice: "sw2",
    symptom: "Interface eth0 utilization at 92% (normally 45%)",
    childAlertCount: 5,
    blastRadius: ["srv2", "db1", "sw2"],
    createdAt: "2026-11-18T15:30:00Z",
    durationSeconds: 3600,
  },
  {
    incidentId: "inc-d4e5f6",
    title: "Root cause: router1 — BGP peer flapping",
    severity: "medium",
    status: "acknowledged",
    rootCauseDevice: "router1",
    symptom: "BGP peer flapped 5 times in 10 minutes",
    childAlertCount: 3,
    blastRadius: ["sw1", "sw2"],
    createdAt: "2026-11-18T14:55:00Z",
    acknowledgedBy: "analyst1",
    durationSeconds: 7200,
  },
  {
    incidentId: "inc-g7h8i9",
    title: "LSASS access on app-server-01",
    severity: "critical",
    status: "resolved",
    rootCauseDevice: "srv1",
    symptom: "Non-Microsoft process accessed LSASS memory",
    childAlertCount: 1,
    blastRadius: [],
    createdAt: "2026-11-18T10:00:00Z",
    resolvedBy: "analyst2",
    durationSeconds: 1800,
  },
];

export const noiseReductionStats = {
  totalIncidents: 3,
  totalChildAlerts: 9,
  totalSuppressed: 8,
  alertsSocWouldSeeWithoutGrouping: 9,
  alertsSocActuallySees: 3,
  noiseReductionPct: 66.7,
};

// ─── D10: Compliance & Reporting ───────────────────────────────────────────

export interface ComplianceFramework {
  name: string;
  fullName: string;
  controlCount: number;
  satisfied: number;
  partial: number;
  gaps: number;
  compliancePct: number;
}

export const complianceFrameworks: ComplianceFramework[] = [
  { name: "soc2", fullName: "SOC 2 Type II", controlCount: 8, satisfied: 8, partial: 0, gaps: 0, compliancePct: 100.0 },
  { name: "iso27001", fullName: "ISO 27001:2022", controlCount: 10, satisfied: 9, partial: 1, gaps: 0, compliancePct: 95.0 },
  { name: "nist800-53", fullName: "NIST SP 800-53 Rev 5", controlCount: 12, satisfied: 11, partial: 0, gaps: 1, compliancePct: 91.7 },
];

export interface ReportRecord {
  reportId: string;
  framework: string;
  format: "pdf" | "csv";
  period: string;
  generatedBy: string;
  generatedAt: string;
  fileSize: number;
  status: "completed" | "pending" | "failed";
}

export const reportHistory: ReportRecord[] = [
  { reportId: "rpt-abc123", framework: "soc2", format: "pdf", period: "2026-Q4", generatedBy: "scheduler", generatedAt: "2026-12-01T07:00:00Z", fileSize: 245678, status: "completed" },
  { reportId: "rpt-def456", framework: "iso27001", format: "pdf", period: "2026-Q4", generatedBy: "admin@HSb", generatedAt: "2026-11-18T14:00:00Z", fileSize: 189234, status: "completed" },
  { reportId: "rpt-ghi789", framework: "nist800-53", format: "csv", period: "2026-11", generatedBy: "scheduler", generatedAt: "2026-12-01T07:00:00Z", fileSize: 45123, status: "completed" },
];

// ─── D11: Governance ──────────────────────────────────────────────────────

export interface Tenant {
  tenantId: string;
  name: string;
  type: "organization" | "client" | "site";
  status: "active" | "suspended" | "deleted";
  deviceCount: number;
  userCount: number;
  maxDevices: number;
  maxUsers: number;
  parentTenantId?: string;
}

export const tenants: Tenant[] = [
  { tenantId: "orga-acme-corp", name: "Acme Corporation", type: "organization", status: "active", deviceCount: 8500, userCount: 12, maxDevices: 0, maxUsers: 0 },
  { tenantId: "site-acme-hq", name: "Acme HQ Datacenter", type: "site", status: "active", deviceCount: 5000, userCount: 8, maxDevices: 6000, maxUsers: 10, parentTenantId: "orga-acme-corp" },
  { tenantId: "site-acme-tokyo", name: "Acme Tokyo Branch", type: "site", status: "active", deviceCount: 3500, userCount: 4, maxDevices: 4000, maxUsers: 5, parentTenantId: "orga-acme-corp" },
  { tenantId: "orgb-globex", name: "Globex Industries", type: "organization", status: "active", deviceCount: 3200, userCount: 6, maxDevices: 0, maxUsers: 0 },
  { tenantId: "site-globex-frankfurt", name: "Globex Frankfurt", type: "site", status: "suspended", deviceCount: 0, userCount: 0, maxDevices: 2000, maxUsers: 3, parentTenantId: "orgb-globex" },
];

export interface CredentialRecord {
  credId: string;
  name: string;
  credType: string;
  tenantId: string;
  lastUsedAt: string | null;
  lastUsedBy: string | null;
  accessCount: number;
  rotationDueAt: string | null;
  secretHashPreview: string;
}

export const credentials: CredentialRecord[] = [
  { credId: "cred-aaa111", name: "core-switch-snmp", credType: "snmp_v2c", tenantId: "site-acme-hq", lastUsedAt: "2026-11-18T15:30:00Z", lastUsedBy: "poller-1", accessCount: 1247, rotationDueAt: "2027-02-18", secretHashPreview: "a1b2c3d4..." },
  { credId: "cred-bbb222", name: "edge-router-ssh", credType: "ssh_key", tenantId: "site-acme-hq", lastUsedAt: "2026-11-18T12:00:00Z", lastUsedBy: "config-worker", accessCount: 89, rotationDueAt: "2026-12-15", secretHashPreview: "e5f6g7h8..." },
  { credId: "cred-ccc333", name: "aws-cloudtrail-api", credType: "api_token", tenantId: "orga-acme-corp", lastUsedAt: null, lastUsedBy: null, accessCount: 0, rotationDueAt: "2027-01-01", secretHashPreview: "i9j0k1l2..." },
  { credId: "cred-ddd444", name: "snmp-v3-readonly", credType: "snmp_v3", tenantId: "site-acme-tokyo", lastUsedAt: "2026-11-18T15:28:00Z", lastUsedBy: "poller-2", accessCount: 456, rotationDueAt: null, secretHashPreview: "m3n4o5p6..." },
];

export const governanceStats = {
  totalTenants: 5,
  activeTenants: 4,
  suspendedTenants: 1,
  totalCredentials: 4,
  rotationDue: 1,
  roles: ["admin", "noc_operator", "read_only_auditor", "probe"],
};
