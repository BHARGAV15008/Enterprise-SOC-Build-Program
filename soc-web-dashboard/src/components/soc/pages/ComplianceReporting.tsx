"use client";

import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { complianceFrameworks, reportHistory } from "@/lib/phase5-mock-data";

export function ComplianceReporting() {
  const overallCompliance = Math.round(
    complianceFrameworks.reduce((sum, f) => sum + f.compliancePct, 0) / complianceFrameworks.length
  );

  return (
    <div className="space-y-6">
      {/* Overall compliance score */}
      <div className="grid grid-cols-3 gap-6">
        <Card className="p-6 bg-[#111827] border-[#1f2937] col-span-1">
          <p className="text-sm text-gray-400">Overall Compliance</p>
          <div className="flex items-center gap-4 mt-2">
            <div className="text-4xl font-bold" style={{ color: overallCompliance >= 95 ? "#22c55e" : overallCompliance >= 90 ? "#eab308" : "#ef4444" }}>
              {overallCompliance}%
            </div>
            <div className="text-xs text-gray-500">
              {complianceFrameworks.reduce((s, f) => s + f.satisfied, 0)} satisfied<br />
              {complianceFrameworks.reduce((s, f) => s + f.partial, 0)} partial<br />
              {complianceFrameworks.reduce((s, f) => s + f.gaps, 0)} gaps
            </div>
          </div>
        </Card>

        {/* Framework cards */}
        <div className="col-span-2 grid grid-cols-3 gap-4">
          {complianceFrameworks.map(fw => (
            <Card key={fw.name} className="p-4 bg-[#111827] border-[#1f2937]">
              <p className="text-xs text-gray-400">{fw.fullName}</p>
              <p className="text-2xl font-bold mt-1" style={{ color: fw.compliancePct >= 95 ? "#22c55e" : fw.compliancePct >= 90 ? "#eab308" : "#ef4444" }}>
                {fw.compliancePct}%
              </p>
              <div className="mt-2 text-xs space-y-1">
                <div className="flex justify-between"><span className="text-gray-500">Controls:</span><span className="text-gray-300">{fw.controlCount}</span></div>
                <div className="flex justify-between"><span className="text-gray-500">Satisfied:</span><span className="text-green-400">{fw.satisfied}</span></div>
                <div className="flex justify-between"><span className="text-gray-500">Partial:</span><span className="text-yellow-400">{fw.partial}</span></div>
                <div className="flex justify-between"><span className="text-gray-500">Gaps:</span><span className="text-red-400">{fw.gaps}</span></div>
              </div>
            </Card>
          ))}
        </div>
      </div>

      {/* Report generator */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <h3 className="text-lg font-semibold text-white mb-4">Generate Report</h3>
        <div className="flex gap-4 items-end">
          <div className="flex-1">
            <label className="text-xs text-gray-400 mb-1 block">Framework</label>
            <Select defaultValue="soc2">
              <SelectTrigger className="bg-[#0a0e1a] border-[#1f2937] text-white">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {complianceFrameworks.map(fw => (
                  <SelectItem key={fw.name} value={fw.name}>{fw.fullName}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex-1">
            <label className="text-xs text-gray-400 mb-1 block">Format</label>
            <Select defaultValue="pdf">
              <SelectTrigger className="bg-[#0a0e1a] border-[#1f2937] text-white">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="pdf">PDF (executive)</SelectItem>
                <SelectItem value="csv">CSV (audit data)</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="flex-1">
            <label className="text-xs text-gray-400 mb-1 block">Period</label>
            <Select defaultValue="2026-q4">
              <SelectTrigger className="bg-[#0a0e1a] border-[#1f2937] text-white">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="2026-q4">Q4 2026 (Oct–Dec)</SelectItem>
                <SelectItem value="2026-q3">Q3 2026 (Jul–Sep)</SelectItem>
                <SelectItem value="2026-nov">November 2026</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <Button>Generate Report</Button>
        </div>
      </Card>

      {/* Report history */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <h3 className="text-lg font-semibold text-white mb-4">Report History</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-400 border-b border-[#1f2937]">
                <th className="pb-3 pr-4">Report ID</th>
                <th className="pb-3 pr-4">Framework</th>
                <th className="pb-3 pr-4">Format</th>
                <th className="pb-3 pr-4">Period</th>
                <th className="pb-3 pr-4">Generated By</th>
                <th className="pb-3 pr-4">Size</th>
                <th className="pb-3 pr-4">Status</th>
                <th className="pb-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {reportHistory.map(rpt => (
                <tr key={rpt.reportId} className="border-b border-[#1f2937]/50 hover:bg-[#0a0e1a]">
                  <td className="py-3 pr-4 text-gray-300 font-mono text-xs">{rpt.reportId}</td>
                  <td className="py-3 pr-4">
                    <Badge variant="outline" className="text-xs uppercase">{rpt.framework}</Badge>
                  </td>
                  <td className="py-3 pr-4 text-gray-300 uppercase text-xs">{rpt.format}</td>
                  <td className="py-3 pr-4 text-gray-300">{rpt.period}</td>
                  <td className="py-3 pr-4 text-gray-400">{rpt.generatedBy}</td>
                  <td className="py-3 pr-4 text-gray-400">{(rpt.fileSize / 1024).toFixed(1)} KB</td>
                  <td className="py-3 pr-4">
                    <Badge variant={rpt.status === "completed" ? "secondary" : "destructive"} className="text-xs">{rpt.status}</Badge>
                  </td>
                  <td className="py-3">
                    <Button size="sm" variant="outline">Download</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
