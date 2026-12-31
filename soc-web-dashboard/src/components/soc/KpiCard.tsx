"use client";

import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { cn } from "@/lib/utils";
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  YAxis,
  Tooltip,
} from "recharts";

interface KpiCardProps {
  label: string;
  value: string;
  target: string;
  delta: number; // positive = better than target
  trend: number[];
  unit?: string;
}

/**
 * KpiCard — SOC KPI tile with value, target, delta indicator and sparkline.
 */
export function KpiCard({
  label,
  value,
  target,
  delta,
  trend,
  unit,
}: KpiCardProps) {
  const positive = delta > 0.5;
  const neutral = Math.abs(delta) <= 0.5;
  const deltaColor = neutral
    ? "text-[#9ca3af]"
    : positive
      ? "text-[#22c55e]"
      : "text-[#f97316]";
  const DeltaIcon = neutral ? Minus : positive ? ArrowUpRight : ArrowDownRight;

  const data = trend.map((v, i) => ({ i, v }));
  const areaColor = positive ? "#22c55e" : neutral ? "#3b82f6" : "#f97316";

  return (
    <article className="flex flex-col rounded-lg border border-[#1f2937] bg-[#111827] p-4 shadow-sm">
      <header className="flex items-start justify-between">
        <div className="min-w-0">
          <p className="truncate text-xs font-medium uppercase tracking-wide text-[#9ca3af]">
            {label}
          </p>
          <p className="mt-1 text-2xl font-semibold text-[#f9fafb]">{value}</p>
        </div>
        <span
          className={cn(
            "inline-flex items-center gap-1 rounded-md border border-[#1f2937] px-1.5 py-0.5 text-[11px] font-medium",
            deltaColor,
          )}
        >
          <DeltaIcon className="h-3 w-3" />
          {Math.abs(delta).toFixed(1)}%
        </span>
      </header>

      <div className="mt-2 h-10 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart
            data={data}
            margin={{ top: 2, right: 0, bottom: 0, left: 0 }}
          >
            <defs>
              <linearGradient id={`spark-${label}`} x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={areaColor} stopOpacity={0.45} />
                <stop offset="100%" stopColor={areaColor} stopOpacity={0} />
              </linearGradient>
            </defs>
            <YAxis hide domain={["dataMin", "dataMax"]} />
            <Tooltip
              cursor={false}
              contentStyle={{
                background: "#0f1623",
                border: "1px solid #1f2937",
                borderRadius: 6,
                fontSize: 11,
                color: "#f9fafb",
                padding: "4px 8px",
              }}
              labelFormatter={(_, p) =>
                `Day -${(trend.length - 1 - (p?.[0]?.payload?.i ?? 0))}`
              }
              formatter={(v) => [`${v}${unit ? ` ${unit}` : ""}`, ""]}
            />
            <Area
              type="monotone"
              dataKey="v"
              stroke={areaColor}
              strokeWidth={1.5}
              fill={`url(#spark-${label})`}
              isAnimationActive={false}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>

      <footer className="mt-2 flex items-center justify-between border-t border-[#1f2937] pt-2 text-[11px] text-[#9ca3af]">
        <span>Target {target}</span>
        <span className="text-[#6b7280]">7d</span>
      </footer>
    </article>
  );
}
