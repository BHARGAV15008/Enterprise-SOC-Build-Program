"use client";

import { useState } from "react";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { topologyNodes, topologyEdges, topologyChanges, criticalChokepoints } from "@/lib/phase5-mock-data";

const NODE_COLORS: Record<string, string> = {
  router: "#3b82f6",
  switch: "#22c55e",
  firewall: "#ef4444",
  server: "#9ca3af",
  iot: "#a78bfa",
};

const STATUS_COLORS: Record<string, string> = {
  up: "#22c55e",
  down: "#ef4444",
  warning: "#eab308",
};

export function NetworkTopology() {
  const [selectedNode, setSelectedNode] = useState<string | null>(null);

  const selected = topologyNodes.find(n => n.id === selectedNode);
  const neighbors = selected
    ? topologyEdges
        .filter(e => e.source === selectedNode || e.target === selectedNode)
        .map(e => (e.source === selectedNode ? e.target : e.source))
    : [];

  return (
    <div className="space-y-6">
      {/* Topology visualization (SVG-based for zero dependencies) */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-white">Live Network Topology</h3>
            <p className="text-sm text-gray-400">{topologyNodes.length} devices · {topologyEdges.length} links · {criticalChokepoints.length} critical chokepoints</p>
          </div>
          <div className="flex gap-2">
            {Object.entries(NODE_COLORS).map(([type, color]) => (
              <div key={type} className="flex items-center gap-1">
                <div className="w-3 h-3 rounded-full" style={{ backgroundColor: color }} />
                <span className="text-xs text-gray-400 capitalize">{type}</span>
              </div>
            ))}
          </div>
        </div>

        {/* SVG topology graph */}
        <div className="relative h-[500px] bg-[#0a0e1a] rounded-lg border border-[#1f2937] overflow-hidden">
          <svg width="100%" height="100%" className="absolute inset-0">
            {/* Edges */}
            {topologyEdges.map(edge => {
              const srcIdx = topologyNodes.findIndex(n => n.id === edge.source);
              const dstIdx = topologyNodes.findIndex(n => n.id === edge.target);
              if (srcIdx < 0 || dstIdx < 0) return null;
              const sx = 80 + (srcIdx % 4) * 200;
              const sy = 60 + Math.floor(srcIdx / 4) * 150;
              const dx = 80 + (dstIdx % 4) * 200;
              const dy = 60 + Math.floor(dstIdx / 4) * 150;
              return (
                <g key={edge.id}>
                  <line
                    x1={sx} y1={sy}
                    x2={dx} y2={dy}
                    stroke={edge.state === "down" ? "#ef4444" : edge.utilization && edge.utilization > 80 ? "#eab308" : "#3b82f6"}
                    strokeWidth={edge.utilization ? Math.max(1, edge.utilization / 30) : 2}
                    opacity={0.5}
                  />
                  {edge.utilization && (
                    <text
                      x={(sx + dx) / 2}
                      y={(sy + dy) / 2 - 5}
                      fill="#9ca3af" fontSize="10" textAnchor="middle"
                    >
                      {edge.utilization}%
                    </text>
                  )}
                </g>
              );
            })}
            {/* Nodes */}
            {topologyNodes.map((node, i) => {
              const x = 80 + (i % 4) * 200;
              const y = 60 + Math.floor(i / 4) * 150;
              const isSelected = selectedNode === node.id;
              const isChokepoint = criticalChokepoints.includes(node.id);
              return (
                <g key={node.id} onClick={() => setSelectedNode(node.id)} className="cursor-pointer">
                  <circle
                    cx={x} cy={y} r={isSelected ? 28 : 22}
                    fill={NODE_COLORS[node.type]}
                    stroke={isChokepoint ? "#ef4444" : STATUS_COLORS[node.status]}
                    strokeWidth={isChokepoint ? 4 : 2}
                    opacity={isSelected ? 1 : 0.8}
                  />
                  <text x={x} y={y + 45} fill="#f9fafb" fontSize="11" textAnchor="middle" fontWeight="500">
                    {node.label}
                  </text>
                  <text x={x} y={y + 58} fill="#6b7280" fontSize="9" textAnchor="middle">
                    {node.ip}
                  </text>
                  {isChokepoint && (
                    <text x={x} y={y - 30} fill="#ef4444" fontSize="9" textAnchor="middle" fontWeight="bold">
                      ⚠ CHOKEPOINT
                    </text>
                  )}
                </g>
              );
            })}
          </svg>
        </div>
      </Card>

      {/* Selected device panel + Topology changes */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Device detail */}
        <Card className="p-6 bg-[#111827] border-[#1f2937]">
          <h3 className="text-lg font-semibold text-white mb-4">Device Inspector</h3>
          {selected ? (
            <div className="space-y-3">
              <div className="flex items-center gap-3">
                <div className="w-4 h-4 rounded-full" style={{ backgroundColor: NODE_COLORS[selected.type] }} />
                <span className="text-white font-medium">{selected.label}</span>
                <Badge variant="outline" className="text-xs" style={{ color: STATUS_COLORS[selected.status], borderColor: STATUS_COLORS[selected.status] }}>
                  {selected.status.toUpperCase()}
                </Badge>
              </div>
              <div className="grid grid-cols-2 gap-2 text-sm">
                <div><span className="text-gray-400">IP:</span> <span className="text-gray-200">{selected.ip}</span></div>
                <div><span className="text-gray-400">Type:</span> <span className="text-gray-200 capitalize">{selected.type}</span></div>
                <div><span className="text-gray-400">Vendor:</span> <span className="text-gray-200">{selected.vendor}</span></div>
                <div><span className="text-gray-400">SNMP:</span> <span className="text-gray-200">{selected.snmpResponds ? "✓" : "✗"}</span></div>
                {selected.utilization !== undefined && (
                  <div><span className="text-gray-400">Utilization:</span> <span className="text-gray-200">{selected.utilization}%</span></div>
                )}
              </div>
              <div>
                <span className="text-gray-400 text-sm">Neighbors ({neighbors.length}):</span>
                <div className="flex flex-wrap gap-1 mt-1">
                  {neighbors.map(nId => {
                    const n = topologyNodes.find(x => x.id === nId);
                    return n ? <Badge key={nId} variant="secondary" className="text-xs">{n.label}</Badge> : null;
                  })}
                </div>
              </div>
              <Button size="sm" variant="destructive" className="mt-3">Simulate Failure (Blast Radius)</Button>
            </div>
          ) : (
            <p className="text-gray-500 text-sm">Click a device in the topology graph to inspect its details, neighbors, and blast radius.</p>
          )}
        </Card>

        {/* Topology changes */}
        <Card className="p-6 bg-[#111827] border-[#1f2937]">
          <h3 className="text-lg font-semibold text-white mb-4">Recent Topology Changes</h3>
          <div className="space-y-3 max-h-[350px] overflow-y-auto">
            {topologyChanges.map((change, i) => (
              <div key={i} className="flex items-start gap-3 p-3 rounded-lg bg-[#0a0e1a] border border-[#1f2937]">
                <div className="flex-shrink-0 mt-0.5">
                  <Badge variant="outline" className="text-xs" style={{
                    color: change.severity === "high" ? "#ef4444" : change.severity === "medium" ? "#eab308" : "#22c55e",
                    borderColor: change.severity === "high" ? "#ef4444" : change.severity === "medium" ? "#eab308" : "#22c55e",
                  }}>
                    {change.type}
                  </Badge>
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm text-gray-200">{change.details}</p>
                  <p className="text-xs text-gray-500 mt-1">{change.time}</p>
                </div>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
