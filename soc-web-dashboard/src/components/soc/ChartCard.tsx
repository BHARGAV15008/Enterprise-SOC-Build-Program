"use client";

import { cn } from "@/lib/utils";

interface ChartCardProps {
  title: string;
  subtitle?: string;
  children: React.ReactNode;
  className?: string;
  bodyClassName?: string;
  action?: React.ReactNode;
}

/**
 * ChartCard — consistent SOC surface panel used across every page.
 * Dark surface, border, header + body with consistent padding.
 */
export function ChartCard({
  title,
  subtitle,
  children,
  className,
  bodyClassName,
  action,
}: ChartCardProps) {
  return (
    <section
      className={cn(
        "flex flex-col rounded-lg border border-[#1f2937] bg-[#111827] shadow-sm",
        className,
      )}
    >
      <header className="flex items-start justify-between gap-2 border-b border-[#1f2937] px-4 py-3">
        <div className="min-w-0">
          <h3 className="truncate text-sm font-semibold text-[#f9fafb]">
            {title}
          </h3>
          {subtitle && (
            <p className="mt-0.5 text-xs text-[#9ca3af]">{subtitle}</p>
          )}
        </div>
        {action && <div className="shrink-0">{action}</div>}
      </header>
      <div className={cn("flex-1 p-4", bodyClassName)}>{children}</div>
    </section>
  );
}
