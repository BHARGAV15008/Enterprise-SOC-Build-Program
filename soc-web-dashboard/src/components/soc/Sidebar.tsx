"use client";

import {
  LayoutDashboard,
  Gauge,
  ListChecks,
  Crosshair,
  HeartPulse,
  Grid3x3,
  Network,
  Brain,
  AlertOctagon,
  FileCheck,
  ShieldCheck,
  type LucideIcon,
} from "lucide-react";
import { cn } from "@/lib/utils";

export type SectionId =
  | "executive-overview"
  | "soc-operations"
  | "alert-triage"
  | "threat-hunter"
  | "rule-health"
  | "mitre-coverage"
  | "network-topology"
  | "aiops-console"
  | "incident-console"
  | "compliance-reporting"
  | "governance";

interface NavItem {
  id: SectionId;
  label: string;
  badge: string;
  icon: LucideIcon;
}

const NAV: NavItem[] = [
  // Original SOC sections
  { id: "executive-overview", label: "Executive Overview", badge: "D1", icon: LayoutDashboard },
  { id: "soc-operations", label: "SOC Operations", badge: "D2", icon: Gauge },
  { id: "alert-triage", label: "Alert Triage", badge: "D3", icon: ListChecks },
  { id: "threat-hunter", label: "Threat Hunter", badge: "D4", icon: Crosshair },
  { id: "rule-health", label: "Rule Health", badge: "D5", icon: HeartPulse },
  { id: "mitre-coverage", label: "MITRE ATT&CK Coverage", badge: "D6", icon: Grid3x3 },
  // Phase 2-5 new sections
  { id: "network-topology", label: "Network Topology", badge: "D7", icon: Network },
  { id: "aiops-console", label: "AIOps Console", badge: "D8", icon: Brain },
  { id: "incident-console", label: "Incident Console", badge: "D9", icon: AlertOctagon },
  { id: "compliance-reporting", label: "Compliance & Reports", badge: "D10", icon: FileCheck },
  { id: "governance", label: "Governance", badge: "D11", icon: ShieldCheck },
];

interface SidebarProps {
  active: SectionId;
  onSelect: (id: SectionId) => void;
}

export function Sidebar({ active, onSelect }: SidebarProps) {
  return (
    <nav
      aria-label="Dashboard sections"
      className="z-20 flex h-full w-60 shrink-0 flex-col border-r border-[#1f2937] bg-[#0c1320]"
    >
      <div className="px-4 pb-2 pt-4">
        <p className="text-[10px] font-semibold uppercase tracking-[0.18em] text-[#6b7280]">
          Navigation
        </p>
      </div>
      <ul className="flex-1 space-y-1 px-2">
        {NAV.map((item) => {
          const isActive = item.id === active;
          const Icon = item.icon;
          return (
            <li key={item.id}>
              <button
                type="button"
                onClick={() => onSelect(item.id)}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "group flex w-full items-center gap-3 rounded-md px-3 py-2 text-left text-sm transition-colors",
                  isActive
                    ? "bg-[#3b82f6]/15 text-[#f9fafb]"
                    : "text-[#9ca3af] hover:bg-[#1f2937]/60 hover:text-[#f9fafb]",
                )}
              >
                <Icon
                  className={cn(
                    "h-4 w-4 shrink-0",
                    isActive ? "text-[#3b82f6]" : "text-[#6b7280] group-hover:text-[#9ca3af]",
                  )}
                />
                <span className="flex-1 truncate">{item.label}</span>
                <span
                  className={cn(
                    "rounded px-1.5 py-0.5 text-[10px] font-semibold tracking-wide",
                    isActive
                      ? "bg-[#3b82f6] text-white"
                      : "bg-[#1f2937] text-[#9ca3af]",
                  )}
                >
                  {item.badge}
                </span>
              </button>
            </li>
          );
        })}
      </ul>

      <div className="mt-auto space-y-3 border-t border-[#1f2937] p-3 text-[10px] text-[#6b7280]">
        <div className="rounded-md border border-[#1f2937] bg-[#111827] p-3">
          <p className="mb-1 font-semibold uppercase tracking-wide text-[#9ca3af]">
            Stack
          </p>
          <ul className="space-y-0.5">
            <li>Wazuh cluster · 1 master / 6 workers</li>
            <li>Elasticsearch · 9-node hot/warm</li>
            <li>Suricata + Zeek · 4 sensors</li>
            <li>TheHive + Shuffle SOAR</li>
            <li>MISP intel · 14 feeds</li>
          </ul>
        </div>
        <p>v1.0.0 · build 2026.11.18</p>
      </div>
    </nav>
  );
}
