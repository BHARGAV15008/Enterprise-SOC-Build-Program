"use client";

import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  Cell,
  LabelList,
} from "recharts";
import { ChartCard } from "@/components/soc/ChartCard";
import { SeverityBadge } from "@/components/soc/SeverityBadge";
import { SocTooltip } from "@/components/soc/SocTooltip";
import {
  QUEUE_DEPTH_24H,
  ANALYST_UTILIZATION,
  ESCALATION_TREND_24H,
  FP_RATE_BY_FAMILY,
  TOP_RULES_BY_VOLUME,
} from "@/lib/mock-data";

export function SocOperations() {
  return (
    <div className="space-y-6">
      {/* Queue depth + escalation trend */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ChartCard
          title="Alert queue depth"
          subtitle="Last 24h · hourly buckets"
        >
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={QUEUE_DEPTH_24H}
                margin={{ top: 8, right: 12, bottom: 0, left: -8 }}
              >
                <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" />
                <XAxis
                  dataKey="hour"
                  tick={{ fill: "#9ca3af", fontSize: 10 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  interval={3}
                />
                <YAxis
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  width={40}
                />
                <Tooltip content={<SocTooltip />} />
                <Line
                  type="monotone"
                  dataKey="depth"
                  name="Queue depth"
                  stroke="#3b82f6"
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Escalation rate trend"
          subtitle="Last 24h · % of alerts escalated"
        >
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={ESCALATION_TREND_24H}
                margin={{ top: 8, right: 12, bottom: 0, left: -8 }}
              >
                <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" />
                <XAxis
                  dataKey="hour"
                  tick={{ fill: "#9ca3af", fontSize: 10 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  interval={3}
                />
                <YAxis
                  tick={{ fill: "#9ca3af", fontSize: 11 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  width={40}
                  unit="%"
                />
                <Tooltip content={<SocTooltip />} />
                <ReferenceLine
                  y={10}
                  stroke="#f97316"
                  strokeDasharray="4 4"
                  label={{ value: "SLO 10%", fill: "#f97316", fontSize: 10, position: "insideTopRight" }}
                />
                <Line
                  type="monotone"
                  dataKey="rate"
                  name="Escalation %"
                  stroke="#f97316"
                  strokeWidth={2}
                  dot={false}
                  activeDot={{ r: 4 }}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>
      </section>

      {/* Analyst utilization bar chart with target band */}
      <ChartCard
        title="Analyst utilization by shift"
        subtitle="Target band 60–75% · 4 shifts"
      >
        <div className="h-72">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={ANALYST_UTILIZATION}
              margin={{ top: 12, right: 16, bottom: 0, left: -8 }}
              barCategoryGap="22%"
            >
              <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="shift"
                tick={{ fill: "#9ca3af", fontSize: 11 }}
                axisLine={{ stroke: "#1f2937" }}
                tickLine={false}
              />
              <YAxis
                domain={[0, 100]}
                tick={{ fill: "#9ca3af", fontSize: 11 }}
                axisLine={{ stroke: "#1f2937" }}
                tickLine={false}
                width={40}
                unit="%"
              />
              <Tooltip content={<SocTooltip />} />
              <ReferenceLine
                y={60}
                stroke="#22c55e"
                strokeDasharray="4 4"
                label={{ value: "Min 60%", fill: "#22c55e", fontSize: 10, position: "insideBottomRight" }}
              />
              <ReferenceLine
                y={75}
                stroke="#f97316"
                strokeDasharray="4 4"
                label={{ value: "Max 75%", fill: "#f97316", fontSize: 10, position: "insideTopRight" }}
              />
              <Bar dataKey="utilization" name="Utilization %" radius={[4, 4, 0, 0]}>
                {ANALYST_UTILIZATION.map((entry, i) => {
                  const inBand = entry.utilization >= 60 && entry.utilization <= 75;
                  return (
                    <Cell
                      key={i}
                      fill={inBand ? "#3b82f6" : entry.utilization > 75 ? "#f97316" : "#eab308"}
                    />
                  );
                })}
                <LabelList
                  dataKey="utilization"
                  position="top"
                  fill="#9ca3af"
                  fontSize={11}
                  formatter={(v: number) => `${v}%`}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[11px] text-[#9ca3af]">
          {ANALYST_UTILIZATION.map((s) => (
            <span key={s.shift}>
              <span className="text-[#f9fafb]">{s.shift}</span> · {s.window} · {s.headcount} analysts
            </span>
          ))}
        </div>
      </ChartCard>

      {/* FP rate per rule family (horizontal bar) + Top rules table */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-5">
        <ChartCard
          title="FP rate per rule family"
          subtitle="Top 15 families · last 30d"
          className="lg:col-span-3"
          bodyClassName="p-2"
        >
          <div className="h-[420px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                layout="vertical"
                data={FP_RATE_BY_FAMILY}
                margin={{ top: 4, right: 24, bottom: 0, left: 16 }}
              >
                <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" horizontal={false} />
                <XAxis
                  type="number"
                  domain={[0, 30]}
                  tick={{ fill: "#9ca3af", fontSize: 10 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  unit="%"
                />
                <YAxis
                  type="category"
                  dataKey="family"
                  tick={{ fill: "#9ca3af", fontSize: 10 }}
                  axisLine={{ stroke: "#1f2937" }}
                  tickLine={false}
                  width={150}
                />
                <Tooltip content={<SocTooltip />} />
                <Bar dataKey="fpRate" name="FP rate %" radius={[0, 4, 4, 0]} barSize={16}>
                  {FP_RATE_BY_FAMILY.map((f, i) => {
                    const c =
                      f.fpRate >= 18 ? "#dc2626" : f.fpRate >= 10 ? "#f97316" : "#22c55e";
                    return <Cell key={i} fill={c} />;
                  })}
                  <LabelList
                    dataKey="fpRate"
                    position="right"
                    fill="#9ca3af"
                    fontSize={10}
                    formatter={(v: number) => `${v}%`}
                  />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </ChartCard>

        <ChartCard
          title="Top rules by alert volume"
          subtitle="Top 8 · 30d"
          className="lg:col-span-2"
          bodyClassName="p-0"
        >
          <div className="max-h-[420px] overflow-y-auto">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 z-10 border-b border-[#1f2937] bg-[#0c1320]/95 text-[11px] uppercase tracking-wide text-[#9ca3af] backdrop-blur">
                <tr>
                  <th className="px-3 py-2 font-medium">Rule</th>
                  <th className="px-3 py-2 font-medium">Sev</th>
                  <th className="px-3 py-2 text-right font-medium">Alerts</th>
                  <th className="px-3 py-2 text-right font-medium">FP%</th>
                </tr>
              </thead>
              <tbody>
                {TOP_RULES_BY_VOLUME.map((r) => (
                  <tr
                    key={r.id}
                    className="border-b border-[#1f2937]/60 text-[#f9fafb] last:border-0 hover:bg-[#1f2937]/40"
                  >
                    <td className="px-3 py-2">
                      <div className="font-mono text-[11px] text-[#3b82f6]">{r.id}</div>
                      <div className="text-xs text-[#9ca3af]">{r.title}</div>
                    </td>
                    <td className="px-3 py-2">
                      <SeverityBadge severity={r.severity} />
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-xs">{r.alerts30d}</td>
                    <td className="px-3 py-2 text-right font-mono text-xs text-[#9ca3af]">{r.fpRate}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </ChartCard>
      </section>
    </div>
  );
}
