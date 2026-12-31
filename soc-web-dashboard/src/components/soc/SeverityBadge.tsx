"use client";

import { cn } from "@/lib/utils";
import {
  SEVERITY_COLORS,
  SEVERITY_BG,
  type Severity,
} from "@/lib/mock-data";

interface SeverityBadgeProps {
  severity: Severity;
  className?: string;
}

export function SeverityBadge({ severity, className }: SeverityBadgeProps) {
  const color = SEVERITY_COLORS[severity];
  const bg = SEVERITY_BG[severity];
  return (
    <span
      className={cn(
        "inline-flex items-center rounded px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide",
        className,
      )}
      style={{
        color,
        backgroundColor: bg,
        border: `1px solid ${color}55`,
      }}
    >
      {severity}
    </span>
  );
}
