"use client";

import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  AreaChart,
  Area,
  PieChart,
  Pie,
  Cell,
  Legend,
} from "recharts";
import { Clock, Activity, Target, Layers } from "lucide-react";
import { KpiCard } from "@/components/soc/KpiCard";
import { ChartCard } from "@/components/soc/ChartCard";
import { SeverityBadge } from "@/components/soc/SeverityBadge";
import { SocTooltip } from "@/components/soc/SocTooltip";
import {
  KPIS,
  MTTD_TREND,
  MTTR_TREND,
  ALERT_VOLUME_7D,
  TOP_MITRE_TACTICS,
  TOP_INCIDENTS,
  SEVERITY_COLORS,
} from "@/lib/mock-data";

const KPI_ICONS = [Clock, Activity, Target, Layers];

export function ExecutiveOverview() {
  const pieColors = ["#3b82f6", "#f97316", "#dc2626", "#eab308", "#22c55e"];

  return (
    <div className="space-y-6">
      {/* KPI row */}
      <section
        aria-label="Key performance indicators"
        className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
      >
        {KPIS.map((kpi, i) => (
          <KpiCard
            key={kpi.label}
            label={kpi.label}
            value={kpi.value}
            target={kpi.target}
            delta={kpi.delta}
            trend={kpi.trend}
            unit={kpi.unit}
          />
        ))}
      </section>

      {/* MTTD + MTTR line charts */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ChartCard
          title="MTTD — high-severity incidents"
          subtitle="Last 7 days · target ≤ 15 min"
        >
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={MTTD_TREND}
                margin={{ top: 8, right: 12, bottom: 0, left: -8 }}
              >
                <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" />
                <XAxis
                  dataKey="day"
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  width={40}
                />
                <Tooltip content={<SocTooltip />} />
                <ReferenceLine
                  y={15}
                  stroke="#dc2626"
                  strokeDasharray="4 4"
                  label={{ value: "Target 15", fill: "#dc2626", fontSize: 10, position: "insideTopRight" }}
                />
                <Line
                  type="monotone"
                  dataKey="mttd"
                  name="MTTD (min)"
                  stroke="#3b82f6"
                  strokeWidth={2}
                  dot={{ r: 3, fill: "#3b82f6" }}
                  activeDot={{ r: 5 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="MTTR — high-severity incidents"
          subtitle="Last 7 days · target ≤ 60 min"
        >
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={MTTR_TREND}
                margin={{ top: 8, right: 12, bottom: 0, left: -8 }}
              >
                <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" />
                <XAxis
                  dataKey="day"
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  width={40}
                />
                <Tooltip content={<SocTooltip />} />
                <ReferenceLine
                  y={60}
                  stroke="#dc2626"
                  strokeDasharray="4 4"
                  label={{ value: "Target 60", fill: "#dc2626", fontSize: 10, position: "insideTopRight" }}
                />
                <Line
                  type="monotone"
                  dataKey="mttr"
                  name="MTTR (min)"
                  stroke="#22c55e"
                  strokeWidth={2}
                  dot={{ r: 3, fill: "#22c55e" }}
                  activeDot={{ r: 5 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </section>

      {/* Alert volume stacked area + Top MITRE pie */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <ChartCard
          title="Alert volume by severity"
          subtitle="Last 7 days · stacked"
          className="lg:col-span-2"
        >
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={ALERT_VOLUME_7D}
                margin={{ top: 8, right: 12, bottom: 0, left: -8 }}
              >
                <defs>
                  {(["critical", "high", "medium", "low"] as const).map((k) => (
                    <linearGradient key={k} id={`av-${k}`} x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor={SEVERITY_COLORS[cap(k)]} stopOpacity={0.85} />
                      <stop offset="100%" stopColor={SEVERITY_COLORS[cap(k)]} stopOpacity={0.05} />
                    </linearGradient>
                  ))}
                </defs>
                <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" />
                <XAxis
                  dataKey="day"
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  width={40}
                />
                <Tooltip content={<SocTooltip />} />
                <Legend
                  wrapperStyle={{ fontSize: 11, color: "#9ca3af" }}
                  iconType="square"
                  iconSize={8}
                />
                <Area type="monotone" dataKey="critical" name="Critical" stackId="1" stroke={SEVERITY_COLORS.Critical} fill={`url(#av-critical)`} />
                <Area type="monotone" dataKey="high" name="High" stackId="1" stroke={SEVERITY_COLORS.High} fill={`url(#av-high)`} />
                <Area type="monotone" dataKey="medium" name="Medium" stackId="1" stroke={SEVERITY_COLORS.Medium} fill={`url(#av-medium)`} />
                <Area type="monotone" dataKey="low" name="Low" stackId="1" stroke={SEVERITY_COLORS.Low} fill={`url(#av-low)`} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Top 5 MITRE tactics"
          subtitle="Alert share this week"
        >
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={TOP_MITRE_TACTICS}
                  dataKey="value"
                  nameKey="name"
                  innerRadius={48}
                  outerRadius={84}
                  paddingAngle={2}
                  stroke="#0a0e1a"
                  strokeWidth={2}
                >
                  {TOP_MITRE_TACTICS.map((_, i) => (
                    <Cell key={i} fill={pieColors[i % pieColors.length]} />
                  ))}
                </Pie>
                <Tooltip content={<SocTooltip />} />
                <Legend
                  wrapperStyle={{ fontSize: 10, color: "#9ca3af" }}
                  iconType="square"
                  iconSize={8}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </section>

      {/* Top incidents of the week */}
      <ChartCard
        title="Top incidents of the week"
        subtitle="5 most severe incidents, last 7 days"
        bodyClassName="p-0"
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-[#1f2937] bg-[#0c1320]/60 text-[11px] uppercase tracking-wide text-[#9ca3af]">
              <tr>
                <th className="px-4 py-2 font-medium">Timestamp</th>
                <th className="px-4 py-2 font-medium">MITRE Technique</th>
                <th className="px-4 py-2 font-medium">Severity</th>
                <th className="px-4 py-2 font-medium">Host / Asset</th>
                <th className="px-4 py-2 font-medium">Status</th>
              </tr>
            </thead>
            <tbody>
              {TOP_INCIDENTS.map((row, i) => (
                <tr
                  key={i}
                  className="border-b border-[#1f2937]/60 text-[#f9fafb] last:border-0 hover:bg-[#1f2937]/40"
                >
                  <td className="whitespace-nowrap px-4 py-2.5 font-mono text-xs text-[#9ca3af]">
                    {row.timestamp}
                  </td>
                  <td className="px-4 py-2.5">{row.technique}</td>
                  <td className="px-4 py-2.5">
                    <SeverityBadge severity={row.severity} />
                  </td>
                  <td className="px-4 py-2.5 font-mono text-xs text-[#9ca3af]">
                    {row.host}
                  </td>
                  <td className="px-4 py-2.5">
                    <StatusPill status={row.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ChartCard>
    </div>
  );
}

function cap(k: string): "Critical" | "High" | "Medium" | "Low" {
  const map: Record<string, "Critical" | "High" | "Medium" | "Low"> = {
    critical: "Critical",
    high: "High",
    medium: "Medium",
    low: "Low",
  };
  return map[k];
}

function StatusPill({ status }: { status: string }) {
  const palette: Record<string, { bg: string; fg: string; border: string }> = {
    Contained: { bg: "rgba(34,197,94,0.14)", fg: "#22c55e", border: "#22c55e55" },
    Investigating: { bg: "rgba(234,179,8,0.14)", fg: "#eab308", border: "#eab30855" },
    Remediated: { bg: "rgba(59,130,246,0.14)", fg: "#3b82f6", border: "#3b82f655" },
    Escalated: { bg: "rgba(220,38,38,0.14)", fg: "#dc2626", border: "#dc262655" },
  };
  const c = palette[status] ?? palette.Investigating;
  return (
    <span
      className="inline-flex items-center rounded px-2 py-0.5 text-[11px] font-medium"
      style={{ background: c.bg, color: c.fg, border: `1px solid ${c.border}` }}
    >
      {status}
    </span>
  );
}
