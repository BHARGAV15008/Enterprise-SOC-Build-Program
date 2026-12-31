"use client";

import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend,
  Tooltip,
} from "recharts";
import { ChartCard } from "@/components/soc/ChartCard";
import { SeverityBadge } from "@/components/soc/SeverityBadge";
import { StatTile } from "@/components/soc/StatTile";
import { SocTooltip } from "@/components/soc/SocTooltip";
import {
  LIVE_ALERT_QUEUE,
  ALERTS_BY_TACTIC_TRIAGE,
  TOP_SOURCE_IPS,
  INTEL_ENRICHED_COUNT,
} from "@/lib/mock-data";

const PIE_COLORS = [
  "#3b82f6", "#f97316", "#eab308", "#22c55e", "#dc2626",
  "#8b5cf6", "#06b6d4", "#ec4899",
];

const STATUS_STYLES: Record<string, { bg: string; fg: string; border: string }> = {
  New: { bg: "rgba(59,130,246,0.14)", fg: "#3b82f6", border: "#3b82f655" },
  Triage: { bg: "rgba(234,179,8,0.14)", fg: "#eab308", border: "#eab30855" },
  Investigating: { bg: "rgba(249,115,22,0.14)", fg: "#f97316", border: "#f9731655" },
  Escalated: { bg: "rgba(220,38,38,0.14)", fg: "#dc2626", border: "#dc262655" },
  "Closed-FP": { bg: "rgba(107,114,128,0.14)", fg: "#9ca3af", border: "#9ca3af55" },
};

export function AlertTriage() {
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
      {/* Live alert queue */}
      <ChartCard
        title="Live alert queue"
        subtitle="15 most recent · MITRE-tagged · auto-refresh (mock)"
        className="lg:col-span-2"
        bodyClassName="p-0"
        action={
          <span className="inline-flex items-center gap-1 rounded border border-[#22c55e]/30 bg-[#22c55e]/10 px-2 py-0.5 text-[11px] font-medium text-[#22c55e]">
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#22c55e] opacity-75" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-[#22c55e]" />
            </span>
            streaming
          </span>
        }
      >
        <div className="max-h-[680px] overflow-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 z-10 border-b border-[#1f2937] bg-[#0c1320]/95 text-[10px] uppercase tracking-wide text-[#9ca3af] backdrop-blur">
              <tr>
                <th className="px-3 py-2 font-medium">Time</th>
                <th className="px-3 py-2 font-medium">Rule</th>
                <th className="px-3 py-2 font-medium">Sev</th>
                <th className="px-3 py-2 font-medium">MITRE</th>
                <th className="px-3 py-2 font-medium">src_ip</th>
                <th className="px-3 py-2 font-medium">dst_ip</th>
                <th className="px-3 py-2 font-medium">user</th>
                <th className="px-3 py-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {LIVE_ALERT_QUEUE.map((row, i) => {
                const st = STATUS_STYLES[row.status] ?? STATUS_STYLES.New;
                return (
                  <tr
                    key={i}
                    className="border-b border-[#1f2937]/60 text-[#f9fafb] last:border-0 hover:bg-[#1f2937]/50"
                  >
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                      {row.timestamp}
                    </td>
                    <td className="px-3 py-2">
                      <div className="font-mono text-[10px] text-[#3b82f6]">{row.ruleId}</div>
                      <div className="max-w-[180px] truncate text-[#9ca3af]" title={row.ruleDescription}>
                        {row.ruleDescription}
                      </div>
                    </td>
                    <td className="px-3 py-2">
                      <SeverityBadge severity={row.severity} />
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                      {row.mitreTag}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                      {row.srcIp}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                      {row.dstIp}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                      {row.srcUser}
                    </td>
                    <td className="px-3 py-2">
                      <span
                        className="inline-flex items-center rounded px-2 py-0.5 text-[10px] font-medium"
                        style={{ background: st.bg, color: st.fg, border: `1px solid ${st.border}` }}
                      >
                        {row.status}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </ChartCard>

      {/* Right panel */}
      <div className="space-y-4">
        <StatTile
          label="Intel-enriched alerts"
          value={INTEL_ENRICHED_COUNT}
          sub="Last 24h · MISP-scored & tagged"
          accent="#3b82f6"
        />

        <ChartCard
          title="Alerts by MITRE tactic"
          subtitle="Last 24h"
        >
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={ALERTS_BY_TACTIC_TRIAGE}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={36}
                  outerRadius={70}
                  paddingAngle={2}
                  stroke="#0a0e1a"
                  strokeWidth={2}
                >
                  {ALERTS_BY_TACTIC_TRIAGE.map((_, i) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Tooltip content={<SocTooltip />} />
                <Legend
                  wrapperStyle={{ fontSize: 9, color: "#9ca3af", lineHeight: "14px" }}
                  iconType="square"
                  iconSize={7}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Top source IPs"
          subtitle="Last 24h · by alert volume"
          bodyClassName="p-0"
        >
          <table className="w-full text-left text-xs">
            <thead className="border-b border-[#1f2937] text-[10px] uppercase tracking-wide text-[#9ca3af]">
              <tr>
                <th className="px-3 py-2 font-medium">IP</th>
                <th className="px-3 py-2 font-medium">ASN</th>
                <th className="px-3 py-2 text-right font-medium">Alerts</th>
              </tr>
            </thead>
            <tbody>
              {TOP_SOURCE_IPS.map((row, i) => (
                <tr
                  key={i}
                  className="border-b border-[#1f2937]/60 text-[#f9fafb] last:border-0 hover:bg-[#1f2937]/40"
                >
                  <td className="px-3 py-2 font-mono text-[11px]">{row.ip}</td>
                  <td className="px-3 py-2 font-mono text-[10px] text-[#9ca3af]">{row.asn}</td>
                  <td className="px-3 py-2 text-right font-mono">{row.alerts}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </ChartCard>
      </div>
    </div>
  );
}
