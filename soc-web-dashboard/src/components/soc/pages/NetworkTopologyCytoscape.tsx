"use client";

import { useEffect, useRef, useState } from "react";
import cytoscape, { type Core, type ElementDefinition } from "cytoscape";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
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

export function NetworkTopologyCytoscape() {
  const cyRef = useRef<HTMLDivElement>(null);
  const cyInstance = useRef<Core | null>(null);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    if (!cyRef.current || cyInstance.current) return;

    const elements: ElementDefinition[] = [
      ...topologyNodes.map((node) => ({
        data: {
          id: node.id,
          label: node.label,
          ip: node.ip,
          type: node.type,
          vendor: node.vendor,
          status: node.status,
          snmpResponds: node.snmpResponds,
          utilization: node.utilization,
        },
      })),
      ...topologyEdges.map((edge) => ({
        data: {
          id: edge.id,
          source: edge.source,
          target: edge.target,
          protocol: edge.protocol,
          utilization: edge.utilization,
          state: edge.state,
        },
      })),
    ];

    const cy = cytoscape({
      container: cyRef.current,
      elements,
      style: [
        {
          selector: "node",
          style: {
            "background-color": (ele: any) => NODE_COLORS[ele.data("type")] || "#666",
            "border-color": (ele: any) => {
              const status = ele.data("status");
              if (criticalChokepoints.includes(ele.id())) return "#ef4444";
              return STATUS_COLORS[status] || "#444";
            },
            "border-width": (ele: any) => criticalChokepoints.includes(ele.id()) ? 6 : 3,
            label: "data(label)",
            color: "#f9fafb",
            "font-size": "11px",
            "text-valign": "bottom",
            "text-margin-y": 4,
            width: 45,
            height: 45,
            "text-outline-color": "#0a0e1a",
            "text-outline-width": 3,
          },
        },
        {
          selector: "node:selected",
          style: {
            "border-width": 8,
            "border-color": "#3b82f6",
          },
        },
        {
          selector: "edge",
          style: {
            "line-color": (ele: any) => {
              if (ele.data("state") === "down") return "#ef4444";
              const util = ele.data("utilization");
              if (util > 80) return "#eab308";
              return "#3b82f6";
            },
            "target-arrow-color": "#3b82f6",
            "target-arrow-shape": "triangle",
            width: ((ele: any) => {
              const util = ele.data("utilization");
              return util ? Math.max(1, util / 20) : 2;
            }) as any,
            "line-opacity": 0.6,
            label: ((ele: any) => ele.data("utilization") ? `${ele.data("utilization")}%` : "") as any,
            "font-size": "9px",
            color: "#9ca3af",
            "text-background-color": "#0a0e1a",
            "text-background-opacity": 0.8,
            "text-background-padding": 2 as any,
          },
        },
      ],
      layout: {
        name: "cose",
        animate: true,
        animationDuration: 500,
        nodeRepulsion: 8000,
        idealEdgeLength: 120,
      } as any,
      wheelSensitivity: 0.2,
      minZoom: 0.3,
      maxZoom: 3,
    });

    cy.on("tap", "node", (evt: any) => {
      setSelectedNode(evt.target.id());
      cy.elements().removeClass("selected");
      evt.target.addClass("selected");
    });

    cyInstance.current = cy;
    setReady(true);

    return () => {
      cy.destroy();
      cyInstance.current = null;
    };
  }, []);

  const selected = topologyNodes.find((n) => n.id === selectedNode);
  const neighbors = selected
    ? topologyEdges
        .filter((e) => e.source === selectedNode || e.target === selectedNode)
        .map((e) => (e.source === selectedNode ? e.target : e.source))
    : [];

  return (
    <div className="space-y-6">
      {/* Cytoscape topology graph */}
      <Card className="p-4 bg-[#111827] border-[#1f2937]">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h3 className="text-lg font-semibold text-white">Interactive Network Topology</h3>
            <p className="text-sm text-gray-400">
              {topologyNodes.length} devices · {topologyEdges.length} links · {criticalChokepoints.length} critical chokepoints
              {ready && <span className="ml-2 text-green-400">· Cytoscape.js ready</span>}
            </p>
          </div>
          <div className="flex gap-3">
            {Object.entries(NODE_COLORS).map(([type, color]) => (
              <div key={type} className="flex items-center gap-1">
                <div className="w-3 h-3 rounded-full" style={{ backgroundColor: color }} />
                <span className="text-xs text-gray-400 capitalize">{type}</span>
              </div>
            ))}
          </div>
        </div>
        <div
          ref={cyRef}
          role="img"
          aria-label="Network topology graph showing devices and their connections"
          className="h-[500px] rounded-lg border border-[#1f2937] bg-[#0a0e1a] focus:outline-none focus:ring-2 focus:ring-blue-500"
          tabIndex={0}
        />
      </Card>

      {/* Selected device + topology changes */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <Card className="p-6 bg-[#111827] border-[#1f2937]">
          <h3 className="text-lg font-semibold text-white mb-4">Device Inspector</h3>
          {selected ? (
            <div className="space-y-3" role="region" aria-label={`Device details for ${selected.label}`}>
              <div className="flex items-center gap-3">
                <div className="w-4 h-4 rounded-full" style={{ backgroundColor: NODE_COLORS[selected.type] }} />
                <span className="text-white font-medium">{selected.label}</span>
                <Badge variant="outline" style={{ color: STATUS_COLORS[selected.status], borderColor: STATUS_COLORS[selected.status] }}>
                  {selected.status.toUpperCase()}
                </Badge>
              </div>
              <dl className="grid grid-cols-2 gap-2 text-sm">
                <dt className="text-gray-400">IP:</dt>
                <dd className="text-gray-200">{selected.ip}</dd>
                <dt className="text-gray-400">Type:</dt>
                <dd className="text-gray-200 capitalize">{selected.type}</dd>
                <dt className="text-gray-400">Vendor:</dt>
                <dd className="text-gray-200">{selected.vendor}</dd>
                <dt className="text-gray-400">SNMP:</dt>
                <dd className="text-gray-200">{selected.snmpResponds ? "✓" : "✗"}</dd>
                {selected.utilization !== undefined && (
                  <>
                    <dt className="text-gray-400">Utilization:</dt>
                    <dd className="text-gray-200">{selected.utilization}%</dd>
                  </>
                )}
              </dl>
              <div>
                <span className="text-gray-400 text-sm">Neighbors ({neighbors.length}):</span>
                <div className="flex flex-wrap gap-1 mt-1">
                  {neighbors.map((nId) => {
                    const n = topologyNodes.find((x) => x.id === nId);
                    return n ? <Badge key={nId} variant="secondary" className="text-xs">{n.label}</Badge> : null;
                  })}
                </div>
              </div>
            </div>
          ) : (
            <p className="text-gray-500 text-sm" role="note">Click a device in the topology graph to inspect details, neighbors, and blast radius.</p>
          )}
        </Card>

        <Card className="p-6 bg-[#111827] border-[#1f2937]">
          <h3 className="text-lg font-semibold text-white mb-4">Recent Topology Changes</h3>
          <div className="space-y-3 max-h-[350px] overflow-y-auto" role="log" aria-label="Topology changes log">
            {topologyChanges.map((change, i) => (
              <div key={i} className="flex items-start gap-3 p-3 rounded-lg bg-[#0a0e1a] border border-[#1f2937]">
                <Badge variant="outline" className="text-xs flex-shrink-0 mt-0.5" style={{
                  color: change.severity === "high" ? "#ef4444" : change.severity === "medium" ? "#eab308" : "#22c55e",
                  borderColor: change.severity === "high" ? "#ef4444" : change.severity === "medium" ? "#eab308" : "#22c55e",
                }}>
                  {change.type}
                </Badge>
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
