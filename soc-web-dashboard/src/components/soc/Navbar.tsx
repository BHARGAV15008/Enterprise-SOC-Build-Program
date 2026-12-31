"use client";

import { Shield, Activity, Menu } from "lucide-react";

interface NavbarProps {
  onOpenMobileNav?: () => void;
}

/**
 * Navbar — top bar with "HSb SOC Operations Center" branding
 * and a "Live (mock)" indicator. Includes a mobile menu button.
 */
export function Navbar({ onOpenMobileNav }: NavbarProps) {
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[#1f2937] bg-[#0c1320]/95 px-4 backdrop-blur">
      <div className="flex items-center gap-3">
        {onOpenMobileNav && (
          <button
            type="button"
            onClick={onOpenMobileNav}
            aria-label="Open navigation"
            className="flex h-8 w-8 items-center justify-center rounded border border-[#1f2937] text-[#9ca3af] hover:bg-[#1f2937] hover:text-[#f9fafb] lg:hidden"
          >
            <Menu className="h-4 w-4" />
          </button>
        )}
        <div className="flex h-8 w-8 items-center justify-center rounded border border-[#3b82f6]/40 bg-[#3b82f6]/10">
          <Shield className="h-4 w-4 text-[#3b82f6]" />
        </div>
        <div className="leading-tight">
          <h1 className="text-sm font-semibold tracking-wide text-[#f9fafb]">
            HSb SOC Operations Center
          </h1>
          <p className="hidden text-[10px] uppercase tracking-[0.18em] text-[#6b7280] sm:block">
            Enterprise Build Program · 5,000–25,000 endpoints
          </p>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <div className="hidden items-center gap-2 rounded border border-[#1f2937] bg-[#111827] px-2.5 py-1 text-[11px] text-[#9ca3af] md:flex">
          <Activity className="h-3.5 w-3.5 text-[#3b82f6]" />
          <span>Wazuh · Suricata · Zeek · Sigma</span>
        </div>
        <div className="flex items-center gap-2 rounded border border-[#22c55e]/30 bg-[#22c55e]/10 px-2.5 py-1">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-[#22c55e] opacity-75" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-[#22c55e]" />
          </span>
          <span className="text-[11px] font-medium text-[#22c55e]">
            Live (mock)
          </span>
        </div>
      </div>
    </header>
  );
}
