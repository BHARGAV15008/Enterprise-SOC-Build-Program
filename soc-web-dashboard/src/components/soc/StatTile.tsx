"use client";

import { cn } from "@/lib/utils";

interface StatTileProps {
  label: string;
  value: string | number;
  sub?: string;
  accent?: string; // hex color
  className?: string;
  children?: React.ReactNode;
}

/**
 * StatTile — compact KPI tile used inside the Alert Triage right panel.
 */
export function StatTile({ label, value, sub, accent, className, children }: StatTileProps) {
  return (
    <div
      className={cn(
        "rounded-lg border border-[#1f2937] bg-[#111827] p-4",
        className,
      )}
    >
      <div className="flex items-center gap-2">
        {accent && (
          <span
            className="inline-block h-2 w-2 rounded-full"
            style={{ backgroundColor: accent }}
          />
        )}
        <p className="text-[11px] font-medium uppercase tracking-wide text-[#9ca3af]">
          {label}
        </p>
      </div>
      <p className="mt-2 text-2xl font-semibold text-[#f9fafb]">{value}</p>
      {sub && <p className="mt-1 text-xs text-[#6b7280]">{sub}</p>}
      {children && <div className="mt-3">{children}</div>}
    </div>
  );
}
