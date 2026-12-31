"use client";

/**
 * Shared recharts tooltip styling for all SOC charts.
 * Usage:
 *   <Tooltip content={<SocTooltip />} />
 */
export function SocTooltip({ active, payload, label }: {
  active?: boolean;
  payload?: Array<{ name?: string; value?: number | string; color?: string; dataKey?: string }>;
  label?: string | number;
}) {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div
      style={{
        background: "#0f1623",
        border: "1px solid #1f2937",
        borderRadius: 6,
        fontSize: 11,
        color: "#f9fafb",
        padding: "6px 8px",
        boxShadow: "0 6px 18px rgba(0,0,0,0.5)",
      }}
    >
      {label !== undefined && label !== "" && (
        <div style={{ color: "#9ca3af", marginBottom: 2 }}>{label}</div>
      )}
      {payload.map((p, i) => (
        <div
          key={i}
          style={{ display: "flex", alignItems: "center", gap: 6 }}
        >
          <span
            style={{
              display: "inline-block",
              width: 8,
              height: 8,
              borderRadius: 2,
              background: p.color || "#3b82f6",
            }}
          />
          <span style={{ color: "#9ca3af" }}>{p.name ?? p.dataKey}:</span>
          <span style={{ fontWeight: 600 }}>{p.value}</span>
        </div>
      ))}
    </div>
  );
}
