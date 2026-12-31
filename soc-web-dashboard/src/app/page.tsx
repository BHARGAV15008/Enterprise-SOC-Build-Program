"use client";

import { useState } from "react";
import { Navbar } from "@/components/soc/Navbar";
import { Sidebar, type SectionId } from "@/components/soc/Sidebar";
import { ExecutiveOverview } from "@/components/soc/pages/ExecutiveOverview";
import { SocOperations } from "@/components/soc/pages/SocOperations";
import { AlertTriage } from "@/components/soc/pages/AlertTriage";
import { ThreatHunter } from "@/components/soc/pages/ThreatHunter";
import { RuleHealth } from "@/components/soc/pages/RuleHealth";
import { MitreCoverage } from "@/components/soc/pages/MitreCoverage";
import { NetworkTopologyCytoscape } from "@/components/soc/pages/NetworkTopologyCytoscape";
import { AiopsConsole } from "@/components/soc/pages/AiopsConsole";
import { IncidentConsole } from "@/components/soc/pages/IncidentConsole";
import { ComplianceReporting } from "@/components/soc/pages/ComplianceReporting";
import { GovernanceConsole } from "@/components/soc/pages/GovernanceConsole";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";

const TITLES: Record<SectionId, { title: string; subtitle: string }> = {
  "executive-overview": {
    title: "Executive Overview",
    subtitle: "D1 · Program KPIs and 7-day trends for leadership review",
  },
  "soc-operations": {
    title: "SOC Operations",
    subtitle: "D2 · Queue depth, analyst utilization and rule-family FP rate",
  },
  "alert-triage": {
    title: "Alert Triage",
    subtitle: "D3 · Live alert queue with MITRE tags and intel enrichment",
  },
  "threat-hunter": {
    title: "Threat Hunter",
    subtitle: "D4 · MITRE coverage matrix, retro-search and hunt backlog",
  },
  "rule-health": {
    title: "Rule Health",
    subtitle: "D5 · Detection ratio, alert volume and Sigma change log",
  },
  "mitre-coverage": {
    title: "MITRE ATT&CK Coverage",
    subtitle: "D6 · All 20 Sigma rules organized by MITRE tactic",
  },
  "network-topology": {
    title: "Network Topology",
    subtitle: "D7 · Live L2/L3 topology graph with utilization and health overlays",
  },
  "aiops-console": {
    title: "AIOps Console",
    subtitle: "D8 · Anomaly detection, alert correlation, and NL root cause assistant",
  },
  "incident-console": {
    title: "Incident Console",
    subtitle: "D9 · Parent incidents with child alert suppression and lifecycle management",
  },
  "compliance-reporting": {
    title: "Compliance & Reporting",
    subtitle: "D10 · SOC 2, ISO 27001, NIST 800-53 gap analysis and PDF/CSV report generation",
  },
  "governance": {
    title: "Governance",
    subtitle: "D11 · Multi-tenancy, credential vault, RBAC roles, and audit trail",
  },
};

export default function Home() {
  const [section, setSection] = useState<SectionId>("executive-overview");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const meta = TITLES[section];

  const handleSelect = (id: SectionId) => {
    setSection(id);
    setMobileNavOpen(false);
  };

  return (
    <div className="flex min-h-screen flex-col bg-[#0a0e1a] text-[#f9fafb]">
      <Navbar onOpenMobileNav={() => setMobileNavOpen(true)} />
      <div className="flex flex-1">
        {/* Desktop sidebar */}
        <div className="hidden lg:flex">
          <Sidebar active={section} onSelect={handleSelect} />
        </div>

        {/* Mobile sidebar drawer */}
        <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
          <SheetContent
            side="left"
            className="w-72 border-r border-[#1f2937] bg-[#0c1320] p-0 overflow-y-auto"
          >
            <SheetHeader className="sr-only">
              <SheetTitle>Navigation</SheetTitle>
              <SheetDescription>Choose a dashboard section</SheetDescription>
            </SheetHeader>
            <Sidebar active={section} onSelect={handleSelect} />
          </SheetContent>
        </Sheet>

        <main className="flex-1 overflow-x-hidden">
          <div className="border-b border-[#1f2937] bg-[#0c1320]/60 px-4 py-4 sm:px-6">
            <div className="flex flex-col gap-1 sm:flex-row sm:items-end sm:justify-between">
              <div>
                <h2 className="text-lg font-semibold tracking-tight text-[#f9fafb]">
                  {meta.title}
                </h2>
                <p className="text-xs text-[#9ca3af]">{meta.subtitle}</p>
              </div>
              <div className="hidden items-center gap-2 text-[11px] text-[#6b7280] sm:flex">
                <span className="rounded border border-[#1f2937] bg-[#111827] px-2 py-1 font-mono">
                  data: mock · generated {new Date().toLocaleDateString("en-GB")}
                </span>
              </div>
            </div>
          </div>

          <div className="p-4 sm:p-6">
            {/* Original SOC sections (D1-D6) */}
            {section === "executive-overview" && <ExecutiveOverview />}
            {section === "soc-operations" && <SocOperations />}
            {section === "alert-triage" && <AlertTriage />}
            {section === "threat-hunter" && <ThreatHunter />}
            {section === "rule-health" && <RuleHealth />}
            {section === "mitre-coverage" && <MitreCoverage />}
            {/* Phase 2-5 new sections (D7-D11) */}
            {section === "network-topology" && <NetworkTopologyCytoscape />}
            {section === "aiops-console" && <AiopsConsole />}
            {section === "incident-console" && <IncidentConsole />}
            {section === "compliance-reporting" && <ComplianceReporting />}
            {section === "governance" && <GovernanceConsole />}
          </div>

          <footer className="mt-auto border-t border-[#1f2937] bg-[#0c1320]/60 px-4 py-3 text-[11px] text-[#6b7280] sm:px-6">
            <div className="flex flex-col items-start justify-between gap-1 sm:flex-row sm:items-center">
              <span>
                HSb SOC Operations Center · enterprise platform · 11 dashboard sections
              </span>
              <span className="font-mono">
                20 Sigma rules · 12/14 MITRE tactics · 85% coverage · 3 compliance frameworks · 85% enterprise readiness
              </span>
            </div>
          </footer>
        </main>
      </div>
    </div>
  );
}
