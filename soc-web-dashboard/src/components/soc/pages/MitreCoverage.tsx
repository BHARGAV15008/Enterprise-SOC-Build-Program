"use client";

import { ShieldCheck, Layers3, Activity } from "lucide-react";
import { ChartCard } from "@/components/soc/ChartCard";
import { SeverityBadge } from "@/components/soc/SeverityBadge";
import {
  SIGMA_RULES,
  MITRE_TACTICS,
  TACTICS_COVERED,
  TACTICS_TOTAL,
  SEVERITY_COLORS,
} from "@/lib/mock-data";

function relativeDays(daysAgo: number): string {
  if (daysAgo === 0) return "today";
  if (daysAgo === 1) return "yesterday";
  if (daysAgo === 9999) return "never";
  if (daysAgo < 7) return `${daysAgo}d ago`;
  if (daysAgo < 30) return `${Math.floor(daysAgo / 7)}w ago`;
  return `${Math.floor(daysAgo / 30)}mo ago`;
}

export function MitreCoverage() {
  // Group rules by tactic preserving official MITRE tactic order
  const byTactic = MITRE_TACTICS.map((tactic) => ({
    tactic,
    rules: SIGMA_RULES.filter((r) => r.tactic === tactic),
  })).filter((g) => g.rules.length > 0);

  const coveredTactics = new Set(SIGMA_RULES.map((r) => r.tactic)).size;
  const coveragePct = Math.floor((coveredTactics / TACTICS_TOTAL) * 100);

  return (
    <div className="space-y-6">
      {/* Coverage summary */}
      <ChartCard
        title="MITRE ATT&CK coverage summary"
        subtitle="20 Sigma rules mapped to MITRE tactics & techniques"
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <SummaryStat
            icon={<ShieldCheck className="h-5 w-5" />}
            label="Tactics covered"
            value={`${TACTICS_COVERED} / ${TACTICS_TOTAL}`}
            sub={`${coveragePct}% tactic coverage`}
            color="#22c55e"
          />
          <SummaryStat
            icon={<Layers3 className="h-5 w-5" />}
            label="Sigma rules"
            value={`${SIGMA_RULES.length}`}
            sub="WZ-S001 → WZ-S020"
            color="#3b82f6"
          />
          <SummaryStat
            icon={<Activity className="h-5 w-5" />}
            label="Techniques mapped"
            value={`${SIGMA_RULES.reduce(
              (acc, r) => acc + r.technique.split("+").length,
              0,
            )}`}
            sub="incl. multi-technique rules"
            color="#f97316"
          />
        </div>

        {/* Coverage bar */}
        <div className="mt-4">
          <div className="mb-1 flex items-center justify-between text-[11px] text-[#9ca3af]">
            <span>Tactic coverage</span>
            <span className="font-mono text-[#f9fafb]">{coveragePct}%</span>
          </div>
          <div className="h-2 w-full overflow-hidden rounded-full bg-[#1f2937]">
            <div
              className="h-full rounded-full"
              style={{
                width: `${coveragePct}%`,
                background: "linear-gradient(90deg, #3b82f6, #22c55e)",
              }}
            />
          </div>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {MITRE_TACTICS.map((t) => {
              const has = SIGMA_RULES.some((r) => r.tactic === t);
              return (
                <span
                  key={t}
                  title={`${t} · ${has ? "covered" : "no rule"}`}
                  className="inline-flex items-center gap-1 rounded px-2 py-0.5 text-[10px] font-medium"
                  style={{
                    color: has ? "#22c55e" : "#6b7280",
                    background: has ? "rgba(34,197,94,0.10)" : "rgba(31,41,55,0.5)",
                    border: `1px solid ${has ? "#22c55e55" : "#1f2937"}`,
                  }}
                >
                  <span
                    className="inline-block h-1.5 w-1.5 rounded-full"
                    style={{ backgroundColor: has ? "#22c55e" : "#6b7280" }}
                  />
                  {t}
                </span>
              );
            })}
          </div>
        </div>
      </ChartCard>

      {/* Rule cards organized by tactic */}
      {byTactic.map((group) => (
        <section key={group.tactic} className="space-y-2">
          <div className="flex items-center gap-2">
            <h2 className="text-sm font-semibold text-[#f9fafb]">{group.tactic}</h2>
            <span className="rounded bg-[#1f2937] px-1.5 py-0.5 text-[10px] font-mono text-[#9ca3af]">
              {group.rules.length} rule{group.rules.length === 1 ? "" : "s"}
            </span>
            <div className="h-px flex-1 bg-[#1f2937]" />
          </div>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {group.rules.map((rule) => (
              <RuleCard key={rule.id} rule={rule} />
            ))}
          </div>
        </section>
      ))}
    </div>
  );
}

function SummaryStat({
  icon,
  label,
  value,
  sub,
  color,
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  sub: string;
  color: string;
}) {
  return (
    <div className="rounded-lg border border-[#1f2937] bg-[#0c1320]/60 p-4">
      <div className="flex items-center gap-2">
        <div
          className="flex h-8 w-8 items-center justify-center rounded"
          style={{ background: `${color}1a`, color }}
        >
          {icon}
        </div>
        <div>
          <p className="text-[11px] font-medium uppercase tracking-wide text-[#9ca3af]">
            {label}
          </p>
          <p className="text-xl font-semibold text-[#f9fafb]">{value}</p>
        </div>
      </div>
      <p className="mt-2 text-[11px] text-[#6b7280]">{sub}</p>
    </div>
  );
}

function RuleCard({
  rule,
}: {
  rule: (typeof SIGMA_RULES)[number];
}) {
  const sevColor = SEVERITY_COLORS[rule.severity];
  return (
    <article
      className="group relative overflow-hidden rounded-lg border border-[#1f2937] bg-[#111827] p-4 transition-colors hover:border-[#3b82f6]/40"
      style={{ borderTopColor: sevColor, borderTopWidth: 2 }}
    >
      <header className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="font-mono text-[11px] font-semibold text-[#3b82f6]">
              {rule.id}
            </span>
            <SeverityBadge severity={rule.severity} />
          </div>
          <h3 className="mt-1 text-sm font-medium leading-snug text-[#f9fafb]">
            {rule.title}
          </h3>
        </div>
      </header>

      <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 text-[11px]">
        <div>
          <dt className="text-[#6b7280]">Technique</dt>
          <dd className="mt-0.5 font-mono text-[#9ca3af]">{rule.technique}</dd>
        </div>
        <div>
          <dt className="text-[#6b7280]">Last fired</dt>
          <dd className="mt-0.5 font-mono text-[#9ca3af]">{relativeDays(rule.lastFiredDaysAgo)}</dd>
        </div>
        <div>
          <dt className="text-[#6b7280]">FP rate</dt>
          <dd className="mt-0.5">
            <span
              className="font-mono font-medium"
              style={{
                color:
                  rule.fpRate >= 18 ? "#dc2626" : rule.fpRate >= 10 ? "#f97316" : "#22c55e",
              }}
            >
              {rule.fpRate}%
            </span>
          </dd>
        </div>
        <div>
          <dt className="text-[#6b7280]">Alerts (30d)</dt>
          <dd className="mt-0.5 font-mono text-[#9ca3af]">{rule.alerts30d}</dd>
        </div>
        <div className="col-span-2">
          <dt className="text-[#6b7280]">Source</dt>
          <dd className="mt-0.5 font-mono text-[10px] text-[#9ca3af]">{rule.source}</dd>
        </div>
      </dl>
    </article>
  );
}
