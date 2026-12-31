"use client";

import { useState } from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { anomalyEvents, correlationGroups, suppressedAlerts, aiopsStats } from "@/lib/phase5-mock-data";

export function AiopsConsole() {
  const [question, setQuestion] = useState("");
  const [nlAnswer, setNlAnswer] = useState<string | null>(null);
  const [isThinking, setIsThinking] = useState(false);

  const handleAsk = () => {
    if (!question.trim()) return;
    setIsThinking(true);
    setTimeout(() => {
      setNlAnswer(
        `Based on your question "${question}":\n\nThe affected device (app-server-01) is experiencing slow response because core-switch-02 is showing anomalous behavior. The interface.eth0.in.bytes on core-switch-02 is currently 9,500,000 (normally 500,000), which started 32 minutes ago. There are 5 correlated alerts in the same time window.\n\nRecommendation: Investigate core-switch-02 — high utilization (92%) suggests a traffic anomaly or possible C2 beacon. Check for unexpected outbound flows on Zeek conn.log.`
      );
      setIsThinking(false);
    }, 1500);
  };

  return (
    <div className="space-y-6">
      {/* AIOps stats bar */}
      <div className="grid grid-cols-4 gap-4">
        {[
          { label: "Anomalies Detected", value: aiopsStats.anomaliesDetected, color: "#eab308" },
          { label: "Open Correlations", value: aiopsStats.correlationsOpen, color: "#3b82f6" },
          { label: "Alerts Suppressed", value: aiopsStats.alertsSuppressed, color: "#22c55e" },
          { label: "Noise Reduction", value: `${aiopsStats.noiseReductionPct}%`, color: "#a78bfa" },
        ].map(stat => (
          <Card key={stat.label} className="p-4 bg-[#111827] border-[#1f2937]">
            <p className="text-xs text-gray-400">{stat.label}</p>
            <p className="text-2xl font-bold mt-1" style={{ color: stat.color }}>{stat.value}</p>
          </Card>
        ))}
      </div>

      {/* NL Root Cause Assistant */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <h3 className="text-lg font-semibold text-white mb-3">AI Root Cause Assistant</h3>
        <p className="text-sm text-gray-400 mb-4">Ask a question in plain English about network or security issues.</p>
        <div className="flex gap-2">
          <Input
            value={question}
            onChange={e => setQuestion(e.target.value)}
            onKeyDown={e => e.key === "Enter" && handleAsk()}
            placeholder="e.g., Why is the billing app slow right now?"
            className="bg-[#0a0e1a] border-[#1f2937] text-white"
          />
          <Button onClick={handleAsk} disabled={isThinking}>
            {isThinking ? "Analyzing..." : "Ask"}
          </Button>
        </div>
        {nlAnswer && (
          <div className="mt-4 p-4 rounded-lg bg-[#0a0e1a] border border-[#3b82f6]/30">
            <div className="flex items-start gap-2">
              <div className="w-6 h-6 rounded-full bg-[#3b82f6] flex items-center justify-center text-white text-xs font-bold flex-shrink-0">AI</div>
              <div>
                <pre className="text-sm text-gray-200 whitespace-pre-wrap font-sans">{nlAnswer}</pre>
                <div className="flex gap-2 mt-3">
                  <Badge variant="secondary" className="text-xs">confidence: 0.85</Badge>
                  <Badge variant="secondary" className="text-xs">model: rule-based-v1</Badge>
                </div>
              </div>
            </div>
          </div>
        )}
      </Card>

      {/* Anomaly feed + Correlation groups */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Anomaly feed */}
        <Card className="p-6 bg-[#111827] border-[#1f2937]">
          <h3 className="text-lg font-semibold text-white mb-4">Anomaly Feed</h3>
          <div className="space-y-2 max-h-[400px] overflow-y-auto">
            {anomalyEvents.map((anomaly, i) => (
              <div key={i} className="p-3 rounded-lg bg-[#0a0e1a] border border-[#1f2937]">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-sm font-medium text-white">{anomaly.device}</span>
                  <Badge variant="outline" style={{
                    color: anomaly.score > 0.8 ? "#ef4444" : anomaly.score > 0.6 ? "#eab308" : "#22c55e",
                    borderColor: anomaly.score > 0.8 ? "#ef4444" : anomaly.score > 0.6 ? "#eab308" : "#22c55e",
                  }}>
                    score: {anomaly.score.toFixed(2)}
                  </Badge>
                </div>
                <div className="text-xs text-gray-400">
                  <span className="text-gray-300">{anomaly.metric}</span> · expected: {anomaly.expected} · observed: <span className="text-orange-400">{anomaly.observed}</span>
                </div>
                <div className="text-xs text-gray-500 mt-1">{anomaly.time} · {anomaly.algorithm}</div>
              </div>
            ))}
          </div>
        </Card>

        {/* Correlation groups */}
        <Card className="p-6 bg-[#111827] border-[#1f2937]">
          <h3 className="text-lg font-semibold text-white mb-4">Correlated Alert Groups</h3>
          <div className="space-y-3 max-h-[400px] overflow-y-auto">
            {correlationGroups.map(group => (
              <div key={group.groupId} className="p-3 rounded-lg bg-[#0a0e1a] border border-[#1f2937]">
                <div className="flex items-center justify-between mb-2">
                  <div>
                    <span className="text-sm font-medium text-white">{group.alertCount} alerts</span>
                    <span className="text-xs text-gray-500 ml-2">root: {group.rootDevice}</span>
                  </div>
                  <div className="flex gap-2">
                    <Badge variant="outline" style={{
                      color: group.correlationScore > 0.8 ? "#22c55e" : "#eab308",
                      borderColor: group.correlationScore > 0.8 ? "#22c55e" : "#eab308",
                    }}>
                      {group.correlationScore.toFixed(2)}
                    </Badge>
                    <Badge variant={group.status === "open" ? "destructive" : "secondary"} className="text-xs">
                      {group.status}
                    </Badge>
                  </div>
                </div>
                <div className="flex flex-wrap gap-1">
                  {group.alerts.map(a => (
                    <Badge key={a.alertId} variant="secondary" className="text-xs">
                      {a.ruleId} → {a.device}
                    </Badge>
                  ))}
                </div>
                <p className="text-xs text-gray-500 mt-2">{group.createdAt}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>

      {/* Suppressed alerts */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <h3 className="text-lg font-semibold text-white mb-4">Suppressed Alerts (Storm Context)</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-400 border-b border-[#1f2937]">
                <th className="pb-2 pr-4">Alert ID</th>
                <th className="pb-2 pr-4">Rule</th>
                <th className="pb-2 pr-4">Device</th>
                <th className="pb-2 pr-4">Suppressed By</th>
                <th className="pb-2 pr-4">Reason</th>
                <th className="pb-2">Time</th>
              </tr>
            </thead>
            <tbody>
              {suppressedAlerts.map(a => (
                <tr key={a.alertId} className="border-b border-[#1f2937]/50">
                  <td className="py-2 pr-4 text-gray-300">{a.alertId}</td>
                  <td className="py-2 pr-4 text-gray-300">{a.ruleId}</td>
                  <td className="py-2 pr-4 text-gray-300">{a.device}</td>
                  <td className="py-2 pr-4 text-blue-400">{a.suppressedBy}</td>
                  <td className="py-2 pr-4 text-gray-400">{a.reason}</td>
                  <td className="py-2 text-gray-500">{a.suppressedAt}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
