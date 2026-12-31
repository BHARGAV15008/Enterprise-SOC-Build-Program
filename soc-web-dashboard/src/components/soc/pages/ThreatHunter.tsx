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
} from "recharts";
import { ChartCard } from "@/components/soc/ChartCard";
import { SocTooltip } from "@/components/soc/SocTooltip";
import {
  HEATMAP_BY_TACTIC,
  RETRO_SEARCH_30D,
  HUNT_BACKLOG,
  INTEL_EVENTS,
  heatColor,
  SIGMA_BY_ID,
} from "@/lib/mock-data";

const HUNT_STATUS_STYLES: Record<string, string> = {
  Backlog: "#9ca3af",
  "In Progress": "#3b82f6",
  "Awaiting Review": "#eab308",
  Done: "#22c55e",
};

export function ThreatHunter() {
  const maxCount = Math.max(
    ...HEATMAP_BY_TACTIC.flatMap((g) => g.cells.map((c) => c.count)),
  );

  return (
    <div className="space-y-6">
      {/* MITRE heatmap */}
      <ChartCard
        title="MITRE ATT&CK coverage matrix"
        subtitle={`${HEATMAP_BY_TACTIC.length} tactics · color = alert count (30d) · hover for technique ID`}
        bodyClassName="p-3"
      >
        <div className="space-y-2">
          {HEATMAP_BY_TACTIC.map((group) => (
            <div
              key={group.tactic}
              className="grid grid-cols-[150px_1fr] items-center gap-3"
            >
              <div className="truncate text-[11px] font-medium text-[#9ca3af]" title={group.tactic}>
                {group.tactic}
              </div>
              <div className="flex flex-wrap gap-1.5">
                {group.cells.map((cell, i) => {
                  const bg = heatColor(cell.count, maxCount);
                  const label = SIGMA_BY_ID[cell.ruleId ?? ""]?.id
                    ? `${cell.technique} · ${cell.ruleId}`
                    : `${cell.technique} (no rule)`;
                  return (
                    <div
                      key={`${cell.tactic}-${i}`}
                      title={`${label}\nAlerts (30d): ${cell.count}`}
                      className="group relative flex h-12 min-w-[88px] flex-col items-center justify-center rounded border border-[#1f2937] px-2 text-center"
                      style={{ backgroundColor: bg }}
                    >
                      <span className="font-mono text-[10px] font-semibold text-[#f9fafb]">
                        {cell.technique}
                      </span>
                      <span className="mt-0.5 text-[10px] text-[#e5e7eb]/80">
                        {cell.count}
                      </span>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>

        {/* Heatmap legend */}
        <div className="mt-3 flex items-center justify-end gap-2 text-[10px] text-[#9ca3af]">
          <span>0</span>
          <div
            className="h-2 w-40 rounded"
            style={{
              background:
                "linear-gradient(90deg, #0c1320 0%, rgba(59,130,246,0.6) 40%, #f97316 75%, #dc2626 100%)",
            }}
          />
          <span>{maxCount}+</span>
        </div>
      </ChartCard>

      {/* Retro-search bar chart */}
      <ChartCard
        title="Retro-search results"
        subtitle="Last 30 days · 1 bar per day · color matches hit count"
      >
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={RETRO_SEARCH_30D}
              margin={{ top: 8, right: 12, bottom: 0, left: -16 }}
              barCategoryGap="8%"
            >
              <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" vertical={false} />
              <XAxis
                dataKey="day"
                tick={{ fill: "#9ca3af", fontSize: 9 }}
                axisLine={{ stroke: "#1f2937" }}
                tickLine={false}
                interval={4}
                angle={-25}
                textAnchor="end"
                height={40}
              />
              <YAxis
                tick={{ fill: "#9ca3af", fontSize: 11 }}
                axisLine={{ stroke: "#1f2937" }}
                tickLine={false}
                width={36}
              />
              <Tooltip content={<SocTooltip />} cursor={{ fill: "#1f293740" }} />
              <Bar dataKey="hits" name="Hits" radius={[2, 2, 0, 0]}>
                {RETRO_SEARCH_30D.map((d, i) => {
                  const c =
                    d.hits >= 12 ? "#dc2626" : d.hits >= 8 ? "#f97316" : d.hits >= 5 ? "#eab308" : "#22c55e";
                  return <Cell key={i} fill={c} />;
                })}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </ChartCard>

      {/* Hunt backlog + intel events */}
      <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <ChartCard
          title="Hunt backlog"
          subtitle="Top 10 active hunts"
          bodyClassName="p-0"
        >
          <div className="max-h-[460px] overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 z-10 border-b border-[#1f2937] bg-[#0c1320]/95 text-[10px] uppercase tracking-wide text-[#9ca3af] backdrop-blur">
                <tr>
                  <th className="px-3 py-2 font-medium">Title</th>
                  <th className="px-3 py-2 font-medium">Owner</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 text-right font-medium">Age</th>
                  <th className="px-3 py-2 text-right font-medium">Techs</th>
                </tr>
              </thead>
              <tbody>
                {HUNT_BACKLOG.map((h, i) => (
                  <tr
                    key={i}
                    className="border-b border-[#1f2937]/60 text-[#f9fafb] last:border-0 hover:bg-[#1f2937]/40"
                  >
                    <td className="px-3 py-2">{h.title}</td>
                    <td className="px-3 py-2 text-[#9ca3af]">{h.owner}</td>
                    <td className="px-3 py-2">
                      <span
                        className="inline-flex items-center rounded px-2 py-0.5 text-[10px] font-medium"
                        style={{
                          background: `${HUNT_STATUS_STYLES[h.status]}22`,
                          color: HUNT_STATUS_STYLES[h.status],
                          border: `1px solid ${HUNT_STATUS_STYLES[h.status]}55`,
                        }}
                      >
                        {h.status}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-right font-mono text-[#9ca3af]">
                      {h.ageDays}d
                    </td>
                    <td className="px-3 py-2 text-right font-mono">{h.techniquesCovered}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </ChartCard>

        <ChartCard
          title="Intel-enriched events"
          subtitle="Last 30d · MISP-scored"
          bodyClassName="p-0"
        >
          <div className="max-h-[460px] overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 z-10 border-b border-[#1f2937] bg-[#0c1320]/95 text-[10px] uppercase tracking-wide text-[#9ca3af] backdrop-blur">
                <tr>
                  <th className="px-3 py-2 font-medium">Time</th>
                  <th className="px-3 py-2 font-medium">MITRE</th>
                  <th className="px-3 py-2 font-medium">src_ip</th>
                  <th className="px-3 py-2 text-right font-medium">MISP</th>
                  <th className="px-3 py-2 font-medium">Tags</th>
                </tr>
              </thead>
              <tbody>
                {INTEL_EVENTS.map((e, i) => (
                  <tr
                    key={i}
                    className="border-b border-[#1f2937]/60 text-[#f9fafb] last:border-0 hover:bg-[#1f2937]/40"
                  >
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                      {e.timestamp}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-[#3b82f6]">
                      {e.mitreId}
                    </td>
                    <td className="whitespace-nowrap px-3 py-2 font-mono text-[10px] text-[#9ca3af]">
                      {e.srcIp}
                    </td>
                    <td className="px-3 py-2 text-right">
                      <span
                        className="font-mono text-[11px] font-semibold"
                        style={{
                          color:
                            e.mispScore >= 80
                              ? "#dc2626"
                              : e.mispScore >= 60
                                ? "#f97316"
                                : "#eab308",
                        }}
                      >
                        {e.mispScore}
                      </span>
                    </td>
                    <td className="px-3 py-2">
                      <div className="flex flex-wrap gap-1">
                        {e.mispTags.map((t) => (
                          <span
                            key={t}
                            className="rounded bg-[#1f2937] px-1.5 py-0.5 font-mono text-[9px] text-[#9ca3af]"
                          >
                            {t}
                          </span>
                        ))}
                      </div>
                    </td>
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
