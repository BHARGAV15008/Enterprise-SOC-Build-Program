/* ============================================================================
 * HSb SOC Operations Center — Mock data layer
 * ----------------------------------------------------------------------------
 * All values are mock. No backend is required. Time series are generated
 * deterministically so charts render the same way on every load.
 * ==========================================================================*/

export type Severity = "Critical" | "High" | "Medium" | "Low";

export interface SigmaRule {
  id: string; // WZ-S001..WZ-S020
  title: string;
  tactic: string; // MITRE tactic (human readable)
  technique: string; // MITRE technique ID, may include "+"
  severity: Severity;
  source: string; // log source(s)
  fpRate: number; // false-positive rate (%)
  lastFiredDaysAgo: number; // 0 = today
  alerts30d: number; // alert volume last 30 days
  ageDays: number; // rule age in days
}

export const SEVERITY_COLORS: Record<Severity, string> = {
  Critical: "#dc2626",
  High: "#f97316",
  Medium: "#eab308",
  Low: "#22c55e",
};

export const SEVERITY_BG: Record<Severity, string> = {
  Critical: "rgba(220, 38, 38, 0.14)",
  High: "rgba(249, 115, 22, 0.14)",
  Medium: "rgba(234, 179, 8, 0.14)",
  Low: "rgba(34, 197, 94, 0.14)",
};

export const SEVERITY_RANK: Record<Severity, number> = {
  Critical: 4,
  High: 3,
  Medium: 2,
  Low: 1,
};

/* ----------------------------------------------------------------------------
 * Sigma rule catalog — 20 rules (WZ-S001 .. WZ-S020)
 * Exact values come from the project specification.
 * ------------------------------------------------------------------------- */
export const SIGMA_RULES: SigmaRule[] = [
  {
    id: "WZ-S001",
    title: "Cloud account login from new geo",
    tactic: "Initial Access",
    technique: "T1078.004",
    severity: "Medium",
    source: "Azure AD",
    fpRate: 22,
    lastFiredDaysAgo: 0,
    alerts30d: 184,
    ageDays: 142,
  },
  {
    id: "WZ-S002",
    title: "Public-facing app exploit",
    tactic: "Initial Access",
    technique: "T1190",
    severity: "High",
    source: "Suricata + nginx",
    fpRate: 8,
    lastFiredDaysAgo: 1,
    alerts30d: 47,
    ageDays: 98,
  },
  {
    id: "WZ-S003",
    title: "Encoded PowerShell + AMSI bypass",
    tactic: "Execution",
    technique: "T1059.001 + T1562.001",
    severity: "High",
    source: "Sysmon EID 1",
    fpRate: 12,
    lastFiredDaysAgo: 0,
    alerts30d: 73,
    ageDays: 121,
  },
  {
    id: "WZ-S004",
    title: "Bash reverse shell pattern",
    tactic: "Execution",
    technique: "T1059.004",
    severity: "High",
    source: "auditd",
    fpRate: 5,
    lastFiredDaysAgo: 2,
    alerts30d: 19,
    ageDays: 110,
  },
  {
    id: "WZ-S005",
    title: "Hidden scheduled task created",
    tactic: "Persistence",
    technique: "T1053.005",
    severity: "Medium",
    source: "Sysmon EID 1+12",
    fpRate: 18,
    lastFiredDaysAgo: 0,
    alerts30d: 61,
    ageDays: 87,
  },
  {
    id: "WZ-S006",
    title: "Run key outside SW distro",
    tactic: "Persistence",
    technique: "T1547.001",
    severity: "Medium",
    source: "Sysmon EID 12-13",
    fpRate: 15,
    lastFiredDaysAgo: 1,
    alerts30d: 38,
    ageDays: 87,
  },
  {
    id: "WZ-S007",
    title: "Kernel exploit signatures",
    tactic: "Privilege Escalation",
    technique: "T1068",
    severity: "High",
    source: "auditd + Suricata",
    fpRate: 6,
    lastFiredDaysAgo: 3,
    alerts30d: 12,
    ageDays: 134,
  },
  {
    id: "WZ-S008",
    title: "High-entropy file decode",
    tactic: "Defense Evasion",
    technique: "T1027",
    severity: "Medium",
    source: "Sysmon EID 1, 11",
    fpRate: 20,
    lastFiredDaysAgo: 0,
    alerts30d: 91,
    ageDays: 76,
  },
  {
    id: "WZ-S009",
    title: "Defender AV disabled",
    tactic: "Defense Evasion",
    technique: "T1562.001",
    severity: "High",
    source: "Win Event 5001",
    fpRate: 4,
    lastFiredDaysAgo: 4,
    alerts30d: 8,
    ageDays: 154,
  },
  {
    id: "WZ-S010",
    title: "LSASS access by non-Microsoft binary",
    tactic: "Credential Access",
    technique: "T1003.001",
    severity: "Critical",
    source: "Sysmon EID 10",
    fpRate: 3,
    lastFiredDaysAgo: 0,
    alerts30d: 23,
    ageDays: 165,
  },
  {
    id: "WZ-S011",
    title: "Password spraying 50+ failed 4625",
    tactic: "Credential Access",
    technique: "T1110.003",
    severity: "High",
    source: "Win Event 4625",
    fpRate: 11,
    lastFiredDaysAgo: 1,
    alerts30d: 56,
    ageDays: 142,
  },
  {
    id: "WZ-S012",
    title: "Domain account enum from non-DC",
    tactic: "Discovery",
    technique: "T1087.002",
    severity: "Low",
    source: "Sysmon EID 1",
    fpRate: 25,
    lastFiredDaysAgo: 5,
    alerts30d: 134,
    ageDays: 64,
  },
  {
    id: "WZ-S013",
    title: "SMB write to ADMIN$ + new service",
    tactic: "Lateral Movement",
    technique: "T1021.002",
    severity: "Critical",
    source: "Suricata + Sysmon",
    fpRate: 2,
    lastFiredDaysAgo: 0,
    alerts30d: 7,
    ageDays: 121,
  },
  {
    id: "WZ-S014",
    title: "Mass file access in user profile",
    tactic: "Collection",
    technique: "T1005",
    severity: "Medium",
    source: "Sysmon EID 11",
    fpRate: 17,
    lastFiredDaysAgo: 2,
    alerts30d: 44,
    ageDays: 71,
  },
  {
    id: "WZ-S015",
    title: "Large outbound to rare ASN",
    tactic: "Exfiltration",
    technique: "T1041",
    severity: "High",
    source: "Zeek conn.log",
    fpRate: 7,
    lastFiredDaysAgo: 1,
    alerts30d: 31,
    ageDays: 58,
  },
  {
    id: "WZ-S016",
    title: "Ransomware file rename .enc",
    tactic: "Impact",
    technique: "T1486",
    severity: "Critical",
    source: "Sysmon EID 11",
    fpRate: 1,
    lastFiredDaysAgo: 0,
    alerts30d: 4,
    ageDays: 49,
  },
  {
    id: "WZ-S017",
    title: "Inhibit recovery (vssadmin/bcdedit)",
    tactic: "Impact",
    technique: "T1490",
    severity: "Critical",
    source: "Sysmon EID 1",
    fpRate: 1,
    lastFiredDaysAgo: 3,
    alerts30d: 6,
    ageDays: 49,
  },
  {
    id: "WZ-S018",
    title: "Beacon-like HTTP from non-browser",
    tactic: "Command & Control",
    technique: "T1071.001",
    severity: "High",
    source: "Zeek http.log",
    fpRate: 14,
    lastFiredDaysAgo: 0,
    alerts30d: 88,
    ageDays: 103,
  },
  {
    id: "WZ-S019",
    title: "DNS tunneling",
    tactic: "Command & Control",
    technique: "T1572",
    severity: "Medium",
    source: "Zeek dns.log",
    fpRate: 19,
    lastFiredDaysAgo: 1,
    alerts30d: 52,
    ageDays: 95,
  },
  {
    id: "WZ-S020",
    title: "Large outbound HTTPS to S3",
    tactic: "Exfiltration",
    technique: "T1567.002",
    severity: "High",
    source: "Zeek + AWS S3 logs",
    fpRate: 9,
    lastFiredDaysAgo: 0,
    alerts30d: 27,
    ageDays: 43,
  },
];

export const SIGMA_BY_ID: Record<string, SigmaRule> = Object.fromEntries(
  SIGMA_RULES.map((r) => [r.id, r]),
);

/* ----------------------------------------------------------------------------
 * MITRE ATT&CK tactics (14) — order matches the official matrix
 * ------------------------------------------------------------------------- */
export const MITRE_TACTICS: string[] = [
  "Initial Access",
  "Execution",
  "Persistence",
  "Privilege Escalation",
  "Defense Evasion",
  "Credential Access",
  "Discovery",
  "Lateral Movement",
  "Collection",
  "Command & Control",
  "Exfiltration",
  "Impact",
  // Two tactics intentionally not covered to make the 12/14 = 85% metric real:
  "Resource Development",
  "Reconnaissance",
];

export const TACTICS_COVERED = 12;
export const TACTICS_TOTAL = 14;

/* Map technique ID -> short label */
export const TECHNIQUE_LABEL: Record<string, string> = {
  "T1078.004": "Valid Cloud Accounts",
  T1190: "Exploit Public-Facing App",
  "T1059.001": "PowerShell",
  "T1562.001": "Disable Tools",
  "T1059.004": "Unix Shell",
  "T1053.005": "Scheduled Task",
  "T1547.001": "Registry Run Keys",
  T1068: "Exploitation for Priv Esc",
  T1027: "Obfuscated Files",
  "T1003.001": "LSASS Memory",
  "T1110.003": "Password Spraying",
  "T1087.002": "Domain Account",
  "T1021.002": "SMB/Windows Admin Shares",
  T1005: "Data from Local System",
  T1041: "Exfil Over C2 Channel",
  T1486: "Encrypted for Impact",
  T1490: "Inhibit System Recovery",
  "T1071.001": "Web Protocols",
  T1572: "Encrypted Channel",
  "T1567.002": "Exfil to Cloud Storage",
};

/* ----------------------------------------------------------------------------
 * Date helpers — last N days as ISO dates (descending = newest first)
 * ------------------------------------------------------------------------- */
const DAY_MS = 24 * 60 * 60 * 1000;

export function isoDaysAgo(daysAgo: number): string {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  d.setTime(d.getTime() - daysAgo * DAY_MS);
  return d.toISOString().slice(0, 10);
}

export function shortDayLabel(daysAgo: number): string {
  const d = new Date();
  d.setHours(0, 0, 0, 0);
  d.setTime(d.getTime() - daysAgo * DAY_MS);
  return d.toLocaleDateString("en-US", { weekday: "short", month: "short", day: "numeric" });
}

export function hhmm(hoursAgo: number): string {
  const d = new Date();
  d.setMinutes(0, 0, 0);
  d.setTime(d.getTime() - hoursAgo * 60 * 60 * 1000);
  return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
}

export function timestampMinutesAgo(min: number): string {
  const d = new Date();
  d.setTime(d.getTime() - min * 60 * 1000);
  return d.toLocaleString("en-GB", {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/* ----------------------------------------------------------------------------
 * Executive Overview (D1)
 * ------------------------------------------------------------------------- */

export interface Kpi {
  label: string;
  value: string;
  target: string;
  delta: number; // % vs target, positive = better than target
  trend: number[]; // sparkline values
  unit: string;
}

// MTTD (high-sev) over last 7 days — target 15 min, current ~14 min
export const MTTD_TREND: { day: string; mttd: number; target: number }[] = [
  { day: shortDayLabel(6), mttd: 17.2, target: 15 },
  { day: shortDayLabel(5), mttd: 16.4, target: 15 },
  { day: shortDayLabel(4), mttd: 15.8, target: 15 },
  { day: shortDayLabel(3), mttd: 14.9, target: 15 },
  { day: shortDayLabel(2), mttd: 14.5, target: 15 },
  { day: shortDayLabel(1), mttd: 13.8, target: 15 },
  { day: shortDayLabel(0), mttd: 14.0, target: 15 },
];

// MTTR (high-sev) over last 7 days — target 60 min, current ~48 min
export const MTTR_TREND: { day: string; mttr: number; target: number }[] = [
  { day: shortDayLabel(6), mttr: 62.5, target: 60 },
  { day: shortDayLabel(5), mttr: 58.1, target: 60 },
  { day: shortDayLabel(4), mttr: 55.3, target: 60 },
  { day: shortDayLabel(3), mttr: 51.0, target: 60 },
  { day: shortDayLabel(2), mttr: 49.7, target: 60 },
  { day: shortDayLabel(1), mttr: 47.4, target: 60 },
  { day: shortDayLabel(0), mttr: 48.0, target: 60 },
];

export const KPIS: Kpi[] = [
  {
    label: "MTTD (high-sev)",
    value: "14.0 min",
    target: "≤ 15 min",
    delta: 6.7,
    trend: MTTD_TREND.map((p) => p.mttd),
    unit: "min",
  },
  {
    label: "MTTR (high-sev)",
    value: "48.0 min",
    target: "≤ 60 min",
    delta: 20.0,
    trend: MTTR_TREND.map((p) => p.mttr),
    unit: "min",
  },
  {
    label: "MITRE Coverage",
    value: "85%",
    target: "≥ 80%",
    delta: 6.25,
    trend: [78, 79, 80, 82, 83, 84, 85],
    unit: "%",
  },
  {
    label: "CMM Level",
    value: "3.2 / 5",
    target: "≥ 3.0",
    delta: 6.7,
    trend: [2.6, 2.7, 2.9, 3.0, 3.0, 3.1, 3.2],
    unit: "",
  },
];

// Alert volume by severity — stacked area over 7 days
export const ALERT_VOLUME_7D: {
  day: string;
  critical: number;
  high: number;
  medium: number;
  low: number;
}[] = [
  { day: shortDayLabel(6), critical: 6, high: 24, medium: 58, low: 92 },
  { day: shortDayLabel(5), critical: 4, high: 31, medium: 64, low: 101 },
  { day: shortDayLabel(4), critical: 8, high: 27, medium: 49, low: 88 },
  { day: shortDayLabel(3), critical: 5, high: 19, medium: 71, low: 117 },
  { day: shortDayLabel(2), critical: 9, high: 33, medium: 60, low: 95 },
  { day: shortDayLabel(1), critical: 3, high: 22, medium: 55, low: 84 },
  { day: shortDayLabel(0), critical: 7, high: 26, medium: 52, low: 79 },
];

// Top 5 MITRE tactics — pie chart (alert count distribution)
export const TOP_MITRE_TACTICS: { name: string; value: number }[] = [
  { name: "Defense Evasion", value: 99 },
  { name: "Command & Control", value: 140 },
  { name: "Credential Access", value: 79 },
  { name: "Exfiltration", value: 58 },
  { name: "Initial Access", value: 231 },
];

// Top incidents of the week (5 rows)
export interface Incident {
  timestamp: string;
  technique: string;
  severity: Severity;
  host: string;
  status: "Contained" | "Investigating" | "Remediated" | "Escalated";
}
export const TOP_INCIDENTS: Incident[] = [
  {
    timestamp: "2026-11-18 03:14 UTC",
    technique: "T1486 — Ransomware file rename",
    severity: "Critical",
    host: "FS-PROD-07",
    status: "Contained",
  },
  {
    timestamp: "2026-11-17 22:48 UTC",
    technique: "T1003.001 — LSASS memory access",
    severity: "Critical",
    host: "DC-EAST-02",
    status: "Escalated",
  },
  {
    timestamp: "2026-11-17 14:02 UTC",
    technique: "T1021.002 — SMB ADMIN$ + service",
    severity: "Critical",
    host: "ENG-LT-318",
    status: "Investigating",
  },
  {
    timestamp: "2026-11-17 09:31 UTC",
    technique: "T1078.004 — Cloud login new geo",
    severity: "Medium",
    host: "azure//corp-svc-identity",
    status: "Remediated",
  },
  {
    timestamp: "2026-11-16 19:12 UTC",
    technique: "T1041 — Large outbound to rare ASN",
    severity: "High",
    host: "EGRESS-FW-01",
    status: "Contained",
  },
];

/* ----------------------------------------------------------------------------
 * SOC Operations (D2)
 * ------------------------------------------------------------------------- */

// Alert queue depth over 24h (line chart, hourly buckets)
export const QUEUE_DEPTH_24H: { hour: string; depth: number }[] = Array.from({ length: 24 }, (_, i) => {
  const h = 24 - 1 - i; // 23..0 hours ago
  // sine-ish daily pattern: dip 02-06, peak 10-14 & 19-22
  const base = 60 + Math.round(45 * Math.sin(((h - 6) / 24) * Math.PI * 2 + 1.2));
  const jitter = ((h * 37) % 11) - 5;
  return { hour: hhmm(h), depth: Math.max(18, base + jitter) };
});

// Analyst utilization by shift — target band 60-75%
export interface ShiftUtil {
  shift: string;
  window: string;
  utilization: number;
  headcount: number;
}
export const ANALYST_UTILIZATION: ShiftUtil[] = [
  { shift: "Shift A", window: "06:00–14:00", utilization: 71, headcount: 6 },
  { shift: "Shift B", window: "14:00–22:00", utilization: 78, headcount: 6 },
  { shift: "Shift C", window: "22:00–06:00", utilization: 54, headcount: 5 },
  { shift: "Shift D", window: "Follow-the-sun", utilization: 63, headcount: 4 },
];

// Escalation rate trend over last 24h (line chart, %)
export const ESCALATION_TREND_24H: { hour: string; rate: number }[] = Array.from(
  { length: 24 },
  (_, i) => {
    const h = 24 - 1 - i;
    const base = 8 + 6 * Math.sin(((h - 4) / 24) * Math.PI * 2);
    const jitter = ((h * 13) % 7) - 3;
    return { hour: hhmm(h), rate: Math.max(2, Math.round(base + jitter)) };
  },
);

// FP rate per rule family (top 15, horizontal bar) — derived from catalog + extra families
export interface RuleFamily {
  family: string;
  fpRate: number;
  alerts30d: number;
}
export const FP_RATE_BY_FAMILY: RuleFamily[] = [
  { family: "Cloud identity (Azure AD)", fpRate: 22, alerts30d: 184 },
  { family: "DNS / Zeek", fpRate: 19, alerts30d: 52 },
  { family: "Discovery / enumeration", fpRate: 25, alerts30d: 134 },
  { family: "High-entropy / decode", fpRate: 20, alerts30d: 91 },
  { family: "Beacon HTTP", fpRate: 14, alerts30d: 88 },
  { family: "Password spray", fpRate: 11, alerts30d: 56 },
  { family: "Cloud storage exfil", fpRate: 9, alerts30d: 27 },
  { family: "Public app exploit", fpRate: 8, alerts30d: 47 },
  { family: "Rare-ASN exfil", fpRate: 7, alerts30d: 31 },
  { family: "Kernel exploit", fpRate: 6, alerts30d: 12 },
  { family: "Bash reverse shell", fpRate: 5, alerts30d: 19 },
  { family: "Defender disabled", fpRate: 4, alerts30d: 8 },
  { family: "LSASS access", fpRate: 3, alerts30d: 23 },
  { family: "SMB ADMIN$ service", fpRate: 2, alerts30d: 7 },
  { family: "Ransomware rename", fpRate: 1, alerts30d: 4 },
];

// Top rules by alert volume (table)
export const TOP_RULES_BY_VOLUME = [...SIGMA_RULES]
  .sort((a, b) => b.alerts30d - a.alerts30d)
  .slice(0, 8)
  .map((r) => ({
    id: r.id,
    title: r.title,
    tactic: r.tactic,
    severity: r.severity,
    alerts30d: r.alerts30d,
    fpRate: r.fpRate,
  }));

/* ----------------------------------------------------------------------------
 * Alert Triage (D3) — live queue of 15 alerts
 * ------------------------------------------------------------------------- */
export interface AlertRow {
  timestamp: string;
  ruleId: string;
  ruleDescription: string;
  severity: Severity;
  mitreTag: string;
  srcIp: string;
  dstIp: string;
  srcUser: string;
  status: "New" | "Triage" | "Investigating" | "Escalated" | "Closed-FP";
}

const SAMPLE_USERS = [
  "j.mercer", "a.kowalski", "svc_backup", "t.osei", "r.fang",
  "m.delgado", "svc_sqlproxy", "k.bauer", "p.singh", "l.haddad",
  "svc_ansible", "e.novak", "b.okafor", "n.yamamoto", "c.ruiz",
];
const SAMPLE_HOSTS = [
  "10.42.7.14", "10.42.7.88", "10.42.9.201", "172.16.4.55", "10.10.2.7",
  "10.10.2.91", "10.20.30.42", "192.168.88.4", "10.50.6.110", "10.50.6.221",
];
const DST_HOSTS = [
  "DC-EAST-02", "FS-PROD-07", "azure//corp-svc", "EGRESS-FW-01", "10.0.0.1",
  "WEB-EDGE-03", "MSSQL-PROD-12", "GH-AZUREAD", "JIRA-PROD-01", "S3://corp-logs",
];
const STATUSES: AlertRow["status"][] = [
  "New", "Triage", "Investigating", "Escalated", "Closed-FP",
];

// Deterministic 15-row queue cycling through every rule
export const LIVE_ALERT_QUEUE: AlertRow[] = Array.from({ length: 15 }, (_, i) => {
  const rule = SIGMA_RULES[i % SIGMA_RULES.length];
  const minAgo = 2 + i * 7 + ((i * 5) % 6);
  const user = SAMPLE_USERS[(i * 3) % SAMPLE_USERS.length];
  const srcIp = SAMPLE_HOSTS[i % SAMPLE_HOSTS.length];
  const dstIp = DST_HOSTS[(i + 4) % DST_HOSTS.length];
  // Cycle status but keep most "New"/"Triage"
  const status: AlertRow["status"] =
    i < 5 ? "New" : i < 9 ? "Triage" : i < 12 ? "Investigating" : i < 14 ? "Escalated" : "Closed-FP";
  return {
    timestamp: timestampMinutesAgo(minAgo),
    ruleId: rule.id,
    ruleDescription: rule.title,
    severity: rule.severity,
    mitreTag: rule.technique,
    srcIp,
    dstIp,
    srcUser: user,
    status,
  };
});

// Right-panel stats for D3
export const ALERTS_BY_TACTIC_TRIAGE: { name: string; value: number }[] = [
  { name: "Initial Access", value: 231 },
  { name: "Credential Access", value: 79 },
  { name: "Defense Evasion", value: 99 },
  { name: "Command & Control", value: 140 },
  { name: "Exfiltration", value: 58 },
  { name: "Execution", value: 92 },
  { name: "Lateral Movement", value: 7 },
  { name: "Impact", value: 10 },
];

export const TOP_SOURCE_IPS: { ip: string; alerts: number; asn: string }[] = [
  { ip: "10.42.7.14", alerts: 47, asn: "AS-internal" },
  { ip: "10.20.30.42", alerts: 38, asn: "AS-internal" },
  { ip: "172.16.4.55", alerts: 29, asn: "AS-internal" },
  { ip: "203.0.113.88", alerts: 22, asn: "AS14061 DO" },
  { ip: "198.51.100.7", alerts: 18, asn: "AS16509 AWS" },
  { ip: "10.50.6.110", alerts: 15, asn: "AS-internal" },
];

export const INTEL_ENRICHED_COUNT = 312;

/* ----------------------------------------------------------------------------
 * Threat Hunter (D4)
 * ------------------------------------------------------------------------- */

// MITRE coverage heatmap — 14 tactics x techniques (alert counts)
export interface HeatmapCell {
  tactic: string;
  technique: string;
  count: number;
  ruleId?: string;
}

export const MITRE_HEATMAP: HeatmapCell[] = (() => {
  const cells: HeatmapCell[] = [];
  // Build cells for each rule; some tactics have multiple techniques in our catalog
  for (const r of SIGMA_RULES) {
    const techniques = r.technique.split("+").map((t) => t.trim());
    for (const t of techniques) {
      cells.push({
        tactic: r.tactic,
        technique: t,
        count: r.alerts30d,
        ruleId: r.id,
      });
    }
  }
  // Add a handful of uncovered technique cells with count=0 for context
  const uncovered: HeatmapCell[] = [
    { tactic: "Resource Development", technique: "T1583", count: 0 },
    { tactic: "Resource Development", technique: "T1587", count: 0 },
    { tactic: "Reconnaissance", technique: "T1592", count: 0 },
    { tactic: "Reconnaissance", technique: "T1595", count: 0 },
  ];
  return [...cells, ...uncovered];
})();

// All techniques present in heatmap, grouped per tactic (for axis labels)
export const HEATMAP_BY_TACTIC: { tactic: string; cells: HeatmapCell[] }[] =
  MITRE_TACTICS.map((tactic) => ({
    tactic,
    cells: MITRE_HEATMAP.filter((c) => c.tactic === tactic),
  })).filter((g) => g.cells.length > 0);

// Retro-search results — 30 days, 1 bar/day, color matches count
export const RETRO_SEARCH_30D: { day: string; hits: number }[] = Array.from(
  { length: 30 },
  (_, i) => {
    const d = 29 - i;
    const base = 4 + Math.round(8 * Math.abs(Math.sin(d / 3.7)));
    const spike = d === 22 ? 14 : d === 11 ? 11 : 0;
    return { day: isoDaysAgo(d), hits: base + spike };
  },
);

// Hunt backlog — 10 hunts
export interface Hunt {
  title: string;
  owner: string;
  status: "Backlog" | "In Progress" | "Awaiting Review" | "Done";
  ageDays: number;
  techniquesCovered: number;
}
export const HUNT_BACKLOG: Hunt[] = [
  { title: "Lateral movement via PsExec/WMI outliers", owner: "K. Bauer", status: "In Progress", ageDays: 3, techniquesCovered: 4 },
  { title: "Living-off-the-land binaries on DCs", owner: "A. Kowalski", status: "In Progress", ageDays: 6, techniquesCovered: 3 },
  { title: "Anomalous Kerberos ticket sizes (Kerberoasting)", owner: "R. Fang", status: "Backlog", ageDays: 9, techniquesCovered: 2 },
  { title: "Exfil via alt DNS resolvers", owner: "T. Osei", status: "Awaiting Review", ageDays: 5, techniquesCovered: 2 },
  { title: "Suspicious PowerShell encoded payloads", owner: "M. Delgado", status: "In Progress", ageDays: 2, techniquesCovered: 3 },
  { title: "Cloud role assumption outside business hours", owner: "P. Singh", status: "Backlog", ageDays: 11, techniquesCovered: 1 },
  { title: "Beacon HTTP to low-reputation ASN", owner: "K. Bauer", status: "Done", ageDays: 14, techniquesCovered: 2 },
  { title: "Hidden scheduled tasks on prod hosts", owner: "L. Haddad", status: "Awaiting Review", ageDays: 7, techniquesCovered: 1 },
  { title: "Mass file access in user profiles", owner: "N. Yamamoto", status: "In Progress", ageDays: 4, techniquesCovered: 1 },
  { title: "Ransomware staging & .enc rename", owner: "B. Okafor", status: "Backlog", ageDays: 1, techniquesCovered: 2 },
];

// Intel-enriched events — last 30d (table)
export interface IntelEvent {
  timestamp: string;
  mitreId: string;
  srcIp: string;
  mispScore: number;
  mispTags: string[];
}
export const INTEL_EVENTS: IntelEvent[] = [
  { timestamp: "2026-11-18 04:21", mitreId: "T1486", srcIp: "10.42.7.14", mispScore: 92, mispTags: ["ransomware", "lockbit3", "tlp:red"] },
  { timestamp: "2026-11-18 02:55", mitreId: "T1071.001", srcIp: "203.0.113.88", mispScore: 78, mispTags: ["c2", "cobalt-strike"] },
  { timestamp: "2026-11-17 23:10", mitreId: "T1003.001", srcIp: "10.20.30.42", mispScore: 88, mispTags: ["credential-theft", "mimikatz"] },
  { timestamp: "2026-11-17 18:44", mitreId: "T1041", srcIp: "198.51.100.7", mispScore: 65, mispTags: ["exfil", "rare-asn"] },
  { timestamp: "2026-11-17 11:02", mitreId: "T1567.002", srcIp: "10.50.6.110", mispScore: 71, mispTags: ["exfil", "cloud-storage"] },
  { timestamp: "2026-11-16 16:30", mitreId: "T1572", srcIp: "10.10.2.7", mispScore: 59, mispTags: ["dns-tunnel", "iodine"] },
  { timestamp: "2026-11-16 09:18", mitreId: "T1059.001", srcIp: "10.10.2.91", mispScore: 83, mispTags: ["powershell", "amsi-bypass"] },
  { timestamp: "2026-11-15 21:07", mitreId: "T1021.002", srcIp: "172.16.4.55", mispScore: 90, mispTags: ["lateral", "smb", "psexec"] },
];

/* ----------------------------------------------------------------------------
 * Rule Health (D5)
 * ------------------------------------------------------------------------- */

// Detection-to-incident ratio gauge — target 10-25%, current ~18%
export const DETECTION_TO_INCIDENT_RATIO = 18; // %
export const DETECTION_RATIO_TARGET_MIN = 10;
export const DETECTION_RATIO_TARGET_MAX = 25;

// Alerts per rule — top 20 (all rules)
export const ALERTS_PER_RULE = [...SIGMA_RULES]
  .sort((a, b) => b.alerts30d - a.alerts30d)
  .map((r) => ({ id: r.id, alerts: r.alerts30d, severity: r.severity }));

// Zero-fire rules — rules with 0 alerts in last 30 days
export const ZERO_FIRE_RULES: SigmaRule[] = [
  // Add 3 synthetic "zero-fire" placeholder rules beyond the catalog
  ...SIGMA_RULES.filter((r) => r.alerts30d === 0),
  {
    id: "WZ-S021",
    title: "Web shell upload to IIS (placeholder)",
    tactic: "Persistence",
    technique: "T1505.003",
    severity: "High",
    source: "IIS logs",
    fpRate: 5,
    lastFiredDaysAgo: 9999,
    alerts30d: 0,
    ageDays: 30,
  },
  {
    id: "WZ-S022",
    title: "Kernel module load (rare, linux)",
    tactic: "Persistence",
    technique: "T1547.006",
    severity: "Medium",
    source: "auditd",
    fpRate: 8,
    lastFiredDaysAgo: 9999,
    alerts30d: 0,
    ageDays: 21,
  },
  {
    id: "WZ-S023",
    title: "AWS IAM DeleteRolePolicy",
    tactic: "Impact",
    technique: "T1531",
    severity: "Medium",
    source: "AWS CloudTrail",
    fpRate: 2,
    lastFiredDaysAgo: 9999,
    alerts30d: 0,
    ageDays: 14,
  },
];

// Rule age distribution — histogram (buckets)
export const RULE_AGE_HISTOGRAM: { bucket: string; count: number }[] = [
  { bucket: "0–30d", count: 3 },
  { bucket: "31–60d", count: 2 },
  { bucket: "61–90d", count: 4 },
  { bucket: "91–120d", count: 4 },
  { bucket: "121–150d", count: 5 },
  { bucket: "151–180d", count: 2 },
];

// Sigma change log — last 10 changes
export interface SigmaChange {
  timestamp: string;
  ruleId: string;
  action: "created" | "updated" | "tuned" | "enabled" | "disabled";
  author: string;
}
export const SIGMA_CHANGELOG: SigmaChange[] = [
  { timestamp: "2026-11-18 06:12", ruleId: "WZ-S016", action: "tuned", author: "soc-tuning-bot" },
  { timestamp: "2026-11-17 22:01", ruleId: "WZ-S020", action: "enabled", author: "k.bauer" },
  { timestamp: "2026-11-17 14:45", ruleId: "WZ-S008", action: "updated", author: "m.delgado" },
  { timestamp: "2026-11-17 09:33", ruleId: "WZ-S001", action: "tuned", author: "soc-tuning-bot" },
  { timestamp: "2026-11-16 19:18", ruleId: "WZ-S018", action: "updated", author: "p.singh" },
  { timestamp: "2026-11-16 11:04", ruleId: "WZ-S013", action: "enabled", author: "k.bauer" },
  { timestamp: "2026-11-15 23:52", ruleId: "WZ-S021", action: "created", author: "r.fang" },
  { timestamp: "2026-11-15 16:30", ruleId: "WZ-S010", action: "tuned", author: "soc-tuning-bot" },
  { timestamp: "2026-11-15 08:11", ruleId: "WZ-S022", action: "created", author: "r.fang" },
  { timestamp: "2026-11-14 21:09", ruleId: "WZ-S019", action: "disabled", author: "k.bauer" },
];

/* ----------------------------------------------------------------------------
 * Helpers
 * ------------------------------------------------------------------------- */
export function severityColor(s: Severity): string {
  return SEVERITY_COLORS[s];
}

export function heatColor(count: number, max: number): string {
  if (count <= 0) return "#0c1320";
  const t = Math.min(1, count / max);
  // Interpolate blue -> orange -> red as intensity rises
  if (t < 0.5) {
    // blue -> orange
    const k = t / 0.5;
    const r = Math.round(59 + (249 - 59) * k);
    const g = Math.round(130 + (115 - 130) * k);
    const b = Math.round(246 + (22 - 246) * k);
    return `rgba(${r}, ${g}, ${b}, ${0.35 + 0.5 * k})`;
  } else {
    const k = (t - 0.5) / 0.5;
    const r = Math.round(249 + (220 - 249) * k);
    const g = Math.round(115 + (38 - 115) * k);
    const b = Math.round(22 + (38 - 22) * k);
    return `rgba(${r}, ${g}, ${b}, ${0.85 + 0.15 * k})`;
  }
}
