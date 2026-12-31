"use client";

import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Cell,
  LabelList,
  RadialBarChart,
  RadialBar,
  PolarAngleAxis,
} from "recharts";
import { ChartCard } from "@/components/soc/ChartCard";
import { SeverityBadge } from "@/components/soc/SeverityBadge";
import { SocTooltip } from "@/components/soc/SocTooltip";
import {
  DETECTION_TO_INCIDENT_RATIO,
  DETECTION_RATIO_TARGET_MIN,
  DETECTION_RATIO_TARGET_MAX,
  ALERTS_PER_RULE,
  ZERO_FIRE_RULES,
  RULE_AGE_HISTOGRAM,
  SIGMA_CHANGELOG,
  SEVERITY_COLORS,
} from "@/lib/mock-data";

const ACTION_STYLES: Record<string, { fg: string; bg: string; border: string }> = {
  created: { fg: "#22c55e", bg: "rgba(34,197,94,0.14)", border: "#22c55e55" },
  enabled: { fg: "#22c55e", bg: "rgba(34,197,94,0.14)", border: "#22c55e55" },
  updated: { fg: "#3b82f6", bg: "rgba(59,130,246,0.14)", border: "#3b82f655" },
  tuned: { fg: "#eab308", bg: "rgba(234,179,8,0.14)", border: "#eab30855" },
  disabled: { fg: "#dc2626", bg: "rgba(220,38,38,0.14)", border: "#dc262655" },
};

export function RuleHealth() {
  // Gauge data — single value 18% with target band 10-25%
  const gaugeData = [{ name: "ratio", value: DETECTION_TO_INCIDENT_RATIO, fill: "#3b82f6" }];
  const inBand =
    DETECTION_TO_INCIDENT_RATIO >= DETECTION_RATIO_TARGET_MIN &&
    DETECTION_TO_INCIDENT_RATIO <= DETECTION_RATIO_TARGET_MAX;

  return (
    <div className="space-y-6">
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {/* Detection-to-incident ratio gauge */}
        <ChartCard
          title="Detection-to-incident ratio"
          subtitle={`Target ${DETECTION_RATIO_TARGET_MIN}–${DETECTION_RATIO_TARGET_MAX}% · current ${DETECTION_TO_INCIDENT_RATIO}%`}
        >
          <div className="relative h-56">
            <ResponsiveContainer width="100%" height="100%">
              <RadialBarChart
                innerRadius="68%"
                outerRadius="100%"
                data={gaugeData}
                startAngle={220}
                endAngle={-40}
                barSize={18}
              >
                <PolarAngleAxis
                  type="number"
                  domain={[0, 40]}
                  angleAxisId={0}
                  tick={false}
                />
                <RadialBar
                  background={{ fill: "#1f2937" }}
                  dataKey="value"
                  cornerRadius={6}
                />
              </RadialBarChart>
            </ResponsiveContainer>
            {/* Target band overlay markers */}
            <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
              <p className="text-4xl font-semibold text-[#f9fafb]">
                {DETECTION_TO_INCIDENT_RATIO}%
              </p>
              <p className="mt-1 text-[11px] text-[#9ca3af]">
                alerts that became incidents
              </p>
              <span
                className="mt-2 inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium"
                style={{
                  color: inBand ? "#22c55e" : "#f97316",
                  background: inBand ? "rgba(34,197,94,0.14)" : "rgba(249,115,22,0.14)",
                  borderColor: inBand ? "#22c55e55" : "#f9731655",
                }}
              >
                {inBand ? "Within target band" : "Outside target band"}
              </span>
            </div>
          </div>
          <div className="mt-2 flex items-center justify-between text-[10px] text-[#9ca3af]">
            <span>0%</span>
            <span className="text-[#22c55e]">▼ {DETECTION_RATIO_TARGET_MIN}%</span>
            <span className="text-[#f97316]">{DETECTION_RATIO_TARGET_MAX}% ▲</span>
            <span>40%</span>
          </div>
        </ChartCard>

        {/* Rule age distribution histogram */}
        <ChartCard
          title="Rule age distribution"
          subtitle="By bucket · across 20 Sigma rules"
          className="lg:col-span-2"
        >
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={RULE_AGE_HISTOGRAM}
                margin={{ top: 12, right: 16, bottom: 0, left: -8 }}
                barCategoryGap="20%"
              >
                <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" vertical={false} />
                <XAxis
                  dataKey="bucket"
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  width={36}
                  allowDecimals={false}
                />
                <Tooltip content={<SocTooltip />} cursor={{ fill: "#1f293740" }} />
                <Bar dataKey="count" name="Rules" radius={[4, 4, 0, 0]} fill="#3b82f6">
                  <LabelList dataKey="count" position="top" fill="#9ca3af" fontSize={11} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </section>

      {/* Alerts per rule horizontal bar — top 20 */}
      <ChartCard
        title="Alerts per rule"
        subtitle="Top 20 Sigma rules · last 30d · color = severity"
        bodyClassName="p-2"
      >
        <div className="h-[520px]">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              layout="vertical"
              data={ALERTS_PER_RULE}
              margin={{ top: 4, right: 32, bottom: 0, left: 8 }}
            >
              <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" horizontal={false} />
              <XAxis
                type="number"
                tick={{ fill: "#9ca3af", fontSize: 10 }}
                axisLine={{ stroke: "#1f2937" }}
                tickLine={false}
              />
              <YAxis
                type="category"
                dataKey="id"
                tick={{ fill: "#9ca3af", fontSize: 10 }}
                axisLine={{ stroke: "#1f2937" }}
                tickLine={false}
                width={70}
              />
              <Tooltip content={<SocTooltip />} cursor={{ fill: "#1f293740" }} />
              <Bar dataKey="alerts" name="Alerts (30d)" radius={[0, 4, 4, 0]} barSize={16}>
                {ALERTS_PER_RULE.map((r, i) => (
                  <Cell key={i} fill={SEVERITY_COLORS[r.severity]} />
                ))}
                <LabelList
                  dataKey="alerts"
                  position="right"
                  fill="#9ca3af"
                  fontSize={10}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      {/* Zero-fire rules + change log */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ChartCard
          title="Zero-fire rules"
          subtitle="0 alerts in last 30 days · review or retire"
          bodyClassName="p-0"
        >
          <div className="max-h-[360px] overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 z-10 border-b border-[#1f2937] bg-[#0c1320]/95 text-[10px] uppercase tracking-wide text-[#9ca3af] backdrop-blur">
                <tr>
                  <th className="px-3 py-2 font-medium">Rule</th>
                  <th className="px-3 py-2 font-medium">Sev</th>
                  <th className="px-3 py-2 font-medium">Last fired</th>
                  <th className="px-3 py-2 text-right font-medium">Age</th>
                </tr>
              </thead>
              <tbody>
                {ZERO_FIRE_RULES.map((r) => (
                  <tr
                    key={r.id}
                    className="border-b border-[#1f2937]/60 text-[#f9fafb] last:border-0 hover:bg-[#1f2937]/40"
                  >
                    <td className="px-3 py-2">
                      <div className="font-mono text-[10px] text-[#3b82f6]">{r.id}</div>
                      <div className="text-[#9ca3af]">{r.title}</div>
                    </td>
                    <td className="px-3 py-2">
                      <SeverityBadge severity={r.severity} />
                    </td>
                    <td className="px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                      {r.lastFiredDaysAgo === 9999 ? "never" : `${r.lastFiredDaysAgo}d ago`}
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-[10px] text-[#9ca3af]">
                      {r.ageDays}d
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </ChartCard>

        <ChartCard
          title="Sigma change log"
          subtitle="Last 10 changes"
          bodyClassName="p-0"
        >
          <div className="max-h-[360px] overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 z-10 border-b border-[#1f2937] bg-[#0c1320]/95 text-[10px] uppercase tracking-wide text-[#9ca3af] backdrop-blur">
                <tr>
                  <th className="px-3 py-2 font-medium">Time</th>
                  <th className="px-3 py-2 font-medium">Rule</th>
                  <th className="px-3 py-2 font-medium">Action</th>
                  <th className="px-3 py-2 font-medium">Author</th>
                </tr>
              </thead>
              <tbody>
                {SIGMA_CHANGELOG.map((c, i) => {
                  const st = ACTION_STYLES[c.action] ?? ACTION_STYLES.updated;
                  return (
                    <tr
                      key={i}
                      className="border-b border-[#1f2937]/60 text-[#f9fafb] last:border-0 hover:bg-[#1f2937]/40"
                    >
                      <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                        {c.timestamp}
                      </td>
                      <td className="px-3 py-2 font-mono text-[10px] text-[#3b82f6]">
                        {c.ruleId}
                      </td>
                      <td className="px-3 py-2">
                        <span
                          className="inline-flex items-center rounded px-2 py-0.5 text-[10px] font-medium"
                          style={{ color: st.fg, background: st.bg, border: `1px solid ${st.border}` }}
                        >
                          {c.action}
                        </span>
                      </td>
                      <td className="px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                        {c.author}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </ChartCard>
      </section>
    </div>
  );
}
