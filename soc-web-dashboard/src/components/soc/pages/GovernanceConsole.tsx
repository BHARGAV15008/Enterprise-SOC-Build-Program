"use client";

import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { tenants, credentials, governanceStats } from "@/lib/phase5-mock-data";

const TENANT_TYPE_COLORS: Record<string, string> = {
  organization: "#3b82f6",
  client: "#a78bfa",
  site: "#22c55e",
};

const CRED_TYPE_LABELS: Record<string, string> = {
  snmp_v2c: "SNMP v2c",
  snmp_v3: "SNMP v3",
  ssh_key: "SSH Key",
  ssh_password: "SSH Password",
  api_token: "API Token",
  webhook_secret: "Webhook Secret",
  db_password: "Database Password",
  custom: "Custom",
};

export function GovernanceConsole() {
  return (
    <div className="space-y-6">
      {/* Governance stats */}
      <div className="grid grid-cols-4 gap-4">
        {[
          { label: "Total Tenants", value: governanceStats.totalTenants, color: "#3b82f6" },
          { label: "Active Tenants", value: governanceStats.activeTenants, color: "#22c55e" },
          { label: "Credentials Vaulted", value: governanceStats.totalCredentials, color: "#a78bfa" },
          { label: "Rotation Due", value: governanceStats.rotationDue, color: "#eab308" },
        ].map(stat => (
          <Card key={stat.label} className="p-4 bg-[#111827] border-[#1f2937]">
            <p className="text-xs text-gray-400">{stat.label}</p>
            <p className="text-2xl font-bold mt-1" style={{ color: stat.color }}>{stat.value}</p>
          </Card>
        ))}
      </div>

      {/* Tenants table */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-lg font-semibold text-white">Tenant Management</h3>
          <Button size="sm">Create Tenant</Button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-400 border-b border-[#1f2937]">
                <th className="pb-3 pr-4">Tenant ID</th>
                <th className="pb-3 pr-4">Name</th>
                <th className="pb-3 pr-4">Type</th>
                <th className="pb-3 pr-4">Status</th>
                <th className="pb-3 pr-4">Devices</th>
                <th className="pb-3 pr-4">Users</th>
                <th className="pb-3 pr-4">Parent</th>
                <th className="pb-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {tenants.map(t => (
                <tr key={t.tenantId} className="border-b border-[#1f2937]/50 hover:bg-[#0a0e1a]">
                  <td className="py-3 pr-4 text-gray-300 font-mono text-xs">{t.tenantId}</td>
                  <td className="py-3 pr-4 text-white">{t.name}</td>
                  <td className="py-3 pr-4">
                    <Badge variant="outline" style={{ color: TENANT_TYPE_COLORS[t.type], borderColor: TENANT_TYPE_COLORS[t.type] }}>
                      {t.type}
                    </Badge>
                  </td>
                  <td className="py-3 pr-4">
                    <Badge variant={t.status === "active" ? "secondary" : "destructive"} className="text-xs">{t.status}</Badge>
                  </td>
                  <td className="py-3 pr-4 text-gray-300">
                    {t.deviceCount.toLocaleString()}
                    {t.maxDevices > 0 && <span className="text-gray-500 text-xs"> / {t.maxDevices.toLocaleString()}</span>}
                  </td>
                  <td className="py-3 pr-4 text-gray-300">{t.userCount}</td>
                  <td className="py-3 pr-4 text-gray-500 text-xs">{t.parentTenantId || "—"}</td>
                  <td className="py-3">
                    {t.status === "active" ? (
                      <Button size="sm" variant="outline">Suspend</Button>
                    ) : (
                      <Button size="sm" variant="default">Activate</Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Credential vault (metadata only — secrets NEVER shown) */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <div className="flex items-center justify-between mb-4">
          <div>
            <h3 className="text-lg font-semibold text-white">Credential Vault</h3>
            <p className="text-sm text-gray-400 mt-1">Secrets are encrypted at rest (Fernet AES-256). Values are never displayed.</p>
          </div>
          <Button size="sm">Add Credential</Button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-gray-400 border-b border-[#1f2937]">
                <th className="pb-3 pr-4">Credential ID</th>
                <th className="pb-3 pr-4">Name</th>
                <th className="pb-3 pr-4">Type</th>
                <th className="pb-3 pr-4">Tenant</th>
                <th className="pb-3 pr-4">Hash (preview)</th>
                <th className="pb-3 pr-4">Access Count</th>
                <th className="pb-3 pr-4">Last Used</th>
                <th className="pb-3 pr-4">Rotation Due</th>
                <th className="pb-3">Actions</th>
              </tr>
            </thead>
            <tbody>
              {credentials.map(c => (
                <tr key={c.credId} className="border-b border-[#1f2937]/50 hover:bg-[#0a0e1a]">
                  <td className="py-3 pr-4 text-gray-300 font-mono text-xs">{c.credId}</td>
                  <td className="py-3 pr-4 text-white">{c.name}</td>
                  <td className="py-3 pr-4">
                    <Badge variant="outline" className="text-xs">{CRED_TYPE_LABELS[c.credType] || c.credType}</Badge>
                  </td>
                  <td className="py-3 pr-4 text-gray-400 font-mono text-xs">{c.tenantId}</td>
                  <td className="py-3 pr-4 text-gray-500 font-mono text-xs">{c.secretHashPreview}</td>
                  <td className="py-3 pr-4 text-gray-300">{c.accessCount}</td>
                  <td className="py-3 pr-4 text-gray-400 text-xs">{c.lastUsedAt || "never"}</td>
                  <td className="py-3 pr-4">
                    {c.rotationDueAt ? (
                      <Badge variant="outline" className="text-xs text-yellow-400 border-yellow-400/30">Due: {c.rotationDueAt}</Badge>
                    ) : (
                      <span className="text-gray-500 text-xs">—</span>
                    )}
                  </td>
                  <td className="py-3">
                    <Button size="sm" variant="outline">Rotate</Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {/* Security notice */}
        <div className="mt-4 p-3 rounded-lg bg-[#0a0e1a] border border-[#22c55e]/20">
          <p className="text-xs text-green-400 flex items-center gap-2">
            <span className="text-base">🔒</span>
            Secrets are encrypted with Fernet (AES-256-CBC + HMAC-SHA256) and are NEVER returned in API responses or displayed in the UI.
            Only metadata (name, type, hash preview, access count) is shown.
          </p>
        </div>
      </Card>

      {/* RBAC roles */}
      <Card className="p-6 bg-[#111827] border-[#1f2937]">
        <h3 className="text-lg font-semibold text-white mb-4">Role-Based Access Control</h3>
        <div className="grid grid-cols-4 gap-4">
          {[
            { role: "admin", permissions: ["Full access", "Config changes", "User management", "Report generation"], color: "#ef4444" },
            { role: "noc_operator", permissions: ["Dashboard view", "Alert acknowledge", "SOAR execute", "Report generate"], color: "#3b82f6" },
            { role: "read_only_auditor", permissions: ["Dashboard view", "Report download", "Audit log read", "Compliance read"], color: "#22c55e" },
            { role: "probe", permissions: ["Ingest metrics", "Ingest flows", "Ingest syslog"], color: "#9ca3af" },
          ].map(r => (
            <div key={r.role} className="p-4 rounded-lg bg-[#0a0e1a] border border-[#1f2937]">
              <Badge variant="outline" style={{ color: r.color, borderColor: r.color }} className="mb-2">{r.role}</Badge>
              <ul className="space-y-1 mt-2">
                {r.permissions.map(p => <li key={p} className="text-xs text-gray-400">• {p}</li>)}
              </ul>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
