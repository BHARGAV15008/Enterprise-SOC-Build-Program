"use client";

import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { parentIncidents, noiseReductionStats } from "@/lib/phase5-mock-data";

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#ef4444",
  high: "#f97316",
  medium: "#eab308",
  low: "#22c55e",
};

const STATUS_VARIANT: Record<string, "destructive" | "default" | "secondary" | "outline"> = {
  open: "destructive",
  acknowledged: "default",
  investigating: "default",
  resolved: "secondary",
  closed: "outline",
};

export function IncidentConsole() {
  return (
    <div className="space-y-6">
      {/* Noise reduction stats */}
      <div className="grid grid-cols-5 gap-4">
        {[
          { label: "Total Incidents", value: noiseReductionStats.totalIncidents, color: "#3b82f6" },
          { label: "Child Alerts", value: noiseReductionStats.totalChildAlerts, color: "#eab308" },
          { label: "Suppressed", value: noiseReductionStats.totalSuppressed, color: "#22c55e" },
          { label: "SOC Sees", value: noiseReductionStats.alertsSocActuallySees, color: "#a78bfa" },
          { label: "Noise Reduction", value: `${noiseReductionStats.noiseReductionPct}%`, color: "#22c55e" },
        ].map(stat => (
          <Card key={stat.label} className="p-4 bg-[#111827] border-[#1f2937]">
            <p className="text-xs text-gray-400">{stat.label}</p>
            <p className="text-2xl font-bold mt-1" style={{ color: stat.color }}>{stat.value}</p>
          </Card>
        ))}
      </div>

      {/* Incident table */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold text-white">Parent Incidents</h3>
          <Badge variant="secondary" className="text-xs">
            {parentIncidents.filter(i => i.status === "open").length} open · {parentIncidents.filter(i => i.status === "acknowledged").length} acknowledged · {parentIncidents.filter(i => i.status === "resolved").length} resolved
          </Badge>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-400 border-b border-[#1f2937]">
                <th className="pb-3 pr-4">Incident ID</th>
                <th className="pb-3 pr-4">Severity</th>
                <th className="pb-3 pr-4">Status</th>
                <th className="pb-3 pr-4">Root Cause</th>
                <th className="pb-3 pr-4">Child Alerts</th>
                <th className="pb-3 pr-4">Blast Radius</th>
                <th className="pb-3 pr-4">Duration</th>
                <th className="pb-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {parentIncidents.map(inc => (
                <tr key={inc.incidentId} className="border-b border-[#1f2937]/50 hover:bg-[#0a0e1a]">
                  <td className="py-3 pr-4">
                    <div className="text-gray-300 font-mono text-xs">{inc.incidentId}</div>
                    <div className="text-gray-200 text-sm">{inc.title}</div>
                  </td>
                  <td className="py-3 pr-4">
                    <Badge variant="outline" style={{ color: SEVERITY_COLORS[inc.severity], borderColor: SEVERITY_COLORS[inc.severity] }}>
                      {inc.severity.toUpperCase()}
                    </Badge>
                  </td>
                  <td className="py-3 pr-4">
                    <Badge variant={STATUS_VARIANT[inc.status]} className="text-xs">{inc.status}</Badge>
                  </td>
                  <td className="py-3 pr-4 text-gray-300">{inc.rootCauseDevice}</td>
                  <td className="py-3 pr-4">
                    <span className="text-gray-300">{inc.childAlertCount}</span>
                    {inc.childAlertCount > 1 && <span className="text-green-500 text-xs ml-1">(suppressed)</span>}
                  </td>
                  <td className="py-3 pr-4">
                    <div className="flex flex-wrap gap-1">
                      {inc.blastRadius.map(d => <Badge key={d} variant="secondary" className="text-xs">{d}</Badge>)}
                      {inc.blastRadius.length === 0 && <span className="text-gray-500 text-xs">none</span>}
                    </div>
                  </td>
                  <td className="py-3 pr-4 text-gray-400 text-xs">
                    {inc.durationSeconds > 3600 ? `${Math.floor(inc.durationSeconds / 3600)}h` : `${Math.floor(inc.durationSeconds / 60)}m`}
                  </td>
                  <td className="py-3">
                    {inc.status === "open" && <Button size="sm" variant="default">Acknowledge</Button>}
                    {inc.status === "acknowledged" && <Button size="sm" variant="default">Resolve</Button>}
                    {inc.status === "resolved" && <Button size="sm" variant="outline">Close</Button>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Incident timeline */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <h3 className="text-lg font-semibold text-white mb-4">Incident Timeline</h3>
        <div className="space-y-4">
          {parentIncidents.map(inc => (
            <div key={inc.incidentId} className="flex gap-4">
              <div className="flex flex-col items-center">
                <div className="w-3 h-3 rounded-full" style={{ backgroundColor: SEVERITY_COLORS[inc.severity] }} />
                <div className="w-0.5 flex-1 bg-[#1f2937]" />
              </div>
              <div className="flex-1 pb-4">
                <div className="flex items-center gap-2">
                  <span className="text-sm font-medium text-white">{inc.title}</span>
                  <Badge variant={STATUS_VARIANT[inc.status]} className="text-xs">{inc.status}</Badge>
                </div>
                <p className="text-xs text-gray-400 mt-1">{inc.symptom}</p>
                <p className="text-xs text-gray-500 mt-1">{inc.createdAt} · {inc.durationSeconds > 3600 ? `${Math.floor(inc.durationSeconds / 3600)}h` : `${Math.floor(inc.durationSeconds / 60)}m`} duration</p>
                {inc.acknowledgedBy && <p className="text-xs text-blue-400 mt-1">Acknowledged by: {inc.acknowledgedBy}</p>}
                {inc.resolvedBy && <p className="text-xs text-green-400 mt-1">Resolved by: {inc.resolvedBy}</p>}
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
