/**
 * API Client — Connects the Next.js dashboard to the backend REST APIs.
 *
 * Architecture:
 *   - Every API call has a mock fallback (from phase5-mock-data.ts)
 *   - If the backend is unreachable (development without Docker), the
 *     dashboard renders with mock data seamlessly
 *   - The API base URL is configurable via NEXT_PUBLIC_API_URL env var
 *   - All calls include the JWT auth token (from localStorage) when available
 *
 * Usage in a page component:
 *   const { data, loading, error } = useApi('/v1/topology/graph')
 *   if (loading) return <Spinner />
 *   if (error) return <MockDataFallback />
 */

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8080";

// ─── Types ──────────────────────────────────────────────────────────────────

export interface ApiResponse<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
  is_mock: boolean;
}

// ─── Token management ─────────────────────────────────────────────────────

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("soc_access_token");
}

export function setToken(token: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem("soc_access_token", token);
}

export function clearToken(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem("soc_access_token");
}

// ─── Core fetch wrapper ────────────────────────────────────────────────────

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  timeoutMs: number = 5000,
): Promise<T> {
  const token = getToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      headers,
      signal: controller.signal,
    });
    clearTimeout(timeout);
    if (!response.ok) {
      throw new Error(`API ${response.status}: ${response.statusText}`);
    }
    return await response.json();
  } catch (err) {
    clearTimeout(timeout);
    throw err;
  }
}

// ─── API methods ───────────────────────────────────────────────────────────

export const api = {
  // ── Topology (Phase 2) ─────────────────────────────────────────────────
  topology: {
    graph: () => apiFetch("/v1/topology/graph?format=cytoscape"),
    devices: (params?: Record<string, string>) => {
      const qs = params ? `?${new URLSearchParams(params)}` : "";
      return apiFetch(`/v1/topology/devices${qs}`);
    },
    blastRadius: (deviceId: string) => apiFetch(`/v1/topology/blast-radius/${deviceId}`),
    changes: (params?: Record<string, string>) => {
      const qs = params ? `?${new URLSearchParams(params)}` : "";
      return apiFetch(`/v1/topology/changes${qs}`);
    },
    chokepoints: () => apiFetch("/v1/topology/critical-chokepoints"),
    health: () => apiFetch("/v1/topology/health"),
  },

  // ── AIOps (Phase 3) ─────────────────────────────────────────────────────
  aiops: {
    health: () => apiFetch("/v1/aiops/health"),
    anomalies: (params?: Record<string, string>) => {
      const qs = params ? `?${new URLSearchParams(params)}` : "";
      return apiFetch(`/v1/aiops/anomalies${qs}`);
    },
    correlations: (params?: Record<string, string>) => {
      const qs = params ? `?${new URLSearchParams(params)}` : "";
      return apiFetch(`/v1/aiops/correlations${qs}`);
    },
    rca: (incidentId: string) => apiFetch(`/v1/aiops/rca/${incidentId}`),
    ask: (question: string, deviceId?: string) =>
      apiFetch("/v1/aiops/rca/ask", {
        method: "POST",
        body: JSON.stringify({ question, affected_device_id: deviceId }),
      }),
    suppressed: () => apiFetch("/v1/aiops/suppressed"),
  },

  // ── Incidents (Phase 5) ─────────────────────────────────────────────────
  incidents: {
    list: (params?: Record<string, string>) => {
      const qs = params ? `?${new URLSearchParams(params)}` : "";
      return apiFetch(`/v1/incidents${qs}`);
    },
    get: (id: string) => apiFetch(`/v1/incidents/${id}`),
    acknowledge: (id: string, acknowledgedBy: string) =>
      apiFetch(`/v1/incidents/${id}/acknowledge`, {
        method: "POST",
        body: JSON.stringify({ acknowledged_by: acknowledgedBy }),
      }),
    resolve: (id: string, resolvedBy: string, note?: string) =>
      apiFetch(`/v1/incidents/${id}/resolve`, {
        method: "POST",
        body: JSON.stringify({ resolved_by: resolvedBy, resolution_note: note || "" }),
      }),
    close: (id: string, closedBy: string, note?: string) =>
      apiFetch(`/v1/incidents/${id}/close`, {
        method: "POST",
        body: JSON.stringify({ closed_by: closedBy, note: note || "" }),
      }),
    noiseReduction: () => apiFetch("/v1/incidents/noise-reduction"),
  },

  // ── Compliance + Reports (Phase 4) ─────────────────────────────────────
  compliance: {
    templates: () => apiFetch("/v1/compliance/templates"),
    status: (framework: string) => apiFetch(`/v1/compliance/${framework}`),
    gap: (framework: string) =>
      apiFetch(`/v1/compliance/${framework}/gap`, { method: "POST" }),
  },
  reports: {
    list: () => apiFetch("/v1/reports"),
    generate: (body: Record<string, unknown>) =>
      apiFetch("/v1/reports/generate", {
        method: "POST",
        body: JSON.stringify(body),
      }),
    download: (reportId: string) =>
      `${API_BASE_URL}/v1/reports/${reportId}/download`,
  },

  // ── Governance (Phase 5) ───────────────────────────────────────────────
  governance: {
    health: () => apiFetch("/v1/governance/health"),
  },
  tenants: {
    list: () => apiFetch("/v1/tenants"),
    get: (id: string) => apiFetch(`/v1/tenants/${id}`),
    create: (body: Record<string, unknown>) =>
      apiFetch("/v1/tenants", { method: "POST", body: JSON.stringify(body) }),
    suspend: (id: string) => apiFetch(`/v1/tenants/${id}/suspend`, { method: "PUT" }),
  },
  credentials: {
    list: (tenantId?: string) => {
      const qs = tenantId ? `?tenant_id=${tenantId}` : "";
      return apiFetch(`/v1/credentials${qs}`);
    },
    get: (id: string) => apiFetch(`/v1/credentials/${id}`),
    store: (body: Record<string, unknown>) =>
      apiFetch("/v1/credentials", { method: "POST", body: JSON.stringify(body) }),
    delete: (id: string) => apiFetch(`/v1/credentials/${id}`, { method: "DELETE" }),
    rotationDue: () => apiFetch("/v1/credentials/rotation-due"),
  },

  // ── Audit (Phase 4) ────────────────────────────────────────────────────
  audit: {
    log: (params?: Record<string, string>) => {
      const qs = params ? `?${new URLSearchParams(params)}` : "";
      return apiFetch(`/v1/audit/log${qs}`);
    },
    verify: () => apiFetch("/v1/audit/verify"),
  },

  // ── Auth (Phase 4) ─────────────────────────────────────────────────────
  auth: {
    status: () => apiFetch("/v1/auth/status"),
    samlMetadata: () => `${API_BASE_URL}/v1/auth/saml/metadata`,
    ldapBind: (username: string, password: string) =>
      apiFetch("/v1/auth/ldap/bind", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      }),
  },
};

// ─── React hook for API calls with mock fallback ──────────────────────────

import { useState, useEffect, useCallback } from "react";

export function useApi<T>(
  fetcher: () => Promise<T>,
  mockFallback: T | null = null,
  deps: unknown[] = [],
): ApiResponse<T> {
  const [data, setData] = useState<T | null>(mockFallback);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [isMock, setIsMock] = useState(false);

  const refetch = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await fetcher();
      setData(result);
      setIsMock(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unknown error");
      if (mockFallback) {
        setData(mockFallback);
        setIsMock(true);
      }
    } finally {
      setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    refetch();
  }, [refetch]);

  return { data, loading, error, is_mock: isMock };
}
