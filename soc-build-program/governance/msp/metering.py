"""governance.msp.metering — Usage metering for billing-grade records.

Tracks per-tenant:
  - Device count (how many network devices are being polled)
  - EPS (events per second ingested)
  - Storage (bytes stored in TimescaleDB + Elasticsearch)
  - Report count (PDF/CSV reports generated)
  - SOAR actions (playbook executions)

Produces billing-grade UsageRecords that can be exported to Stripe/Chargebee.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any


@dataclass
class UsageRecord:
    """A single usage record for a tenant (hourly granularity)."""
    tenant_id: str
    period_start: float          # unix timestamp (hour start)
    period_end: float            # unix timestamp (hour end)
    device_count: int = 0
    eps_avg: float = 0.0         # average events per second
    eps_peak: float = 0.0        # peak EPS during the period
    storage_bytes: int = 0        # total storage used
    reports_generated: int = 0
    soar_actions: int = 0
    alerts_triaged: int = 0
    topology_scans: int = 0

    def to_dict(self) -> dict:
        return {
            "tenant_id": self.tenant_id,
            "period_start": self.period_start,
            "period_end": self.period_end,
            "device_count": self.device_count,
            "eps_avg": round(self.eps_avg, 2),
            "eps_peak": round(self.eps_peak, 2),
            "storage_gb": round(self.storage_bytes / (1024**3), 3),
            "reports_generated": self.reports_generated,
            "soar_actions": self.soar_actions,
            "alerts_triaged": self.alerts_triaged,
            "topology_scans": self.topology_scans,
        }


@dataclass
class BillingReport:
    """Monthly billing report for a tenant."""
    tenant_id: str
    tenant_name: str = ""
    month: str = ""               # e.g., "2026-11"
    device_days: int = 0          # sum of (device_count × days) for the month
    eps_avg_monthly: float = 0.0
    storage_peak_gb: float = 0.0
    reports_count: int = 0
    soar_actions_count: int = 0
    incidents_count: int = 0
    estimated_cost_usd: float = 0.0
    records: list[UsageRecord] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "tenant_id": self.tenant_id,
            "tenant_name": self.tenant_name,
            "month": self.month,
            "device_days": self.device_days,
            "eps_avg_monthly": round(self.eps_avg_monthly, 2),
            "storage_peak_gb": round(self.storage_peak_gb, 3),
            "reports_count": self.reports_count,
            "soar_actions_count": self.soar_actions_count,
            "incidents_count": self.incidents_count,
            "estimated_cost_usd": round(self.estimated_cost_usd, 2),
            "hourly_records": len(self.records),
        }


# Pricing model (per-device, all-inclusive — no per-feature add-ons)
PRICING = {
    "per_device_per_month": 5.00,    # $5/device/month
    "storage_overage_per_gb": 0.10,  # $0.10/GB over included 50GB
    "included_storage_gb": 50,
}


class UsageMeter:
    """Tracks per-tenant usage for billing.

    Usage:
        meter = UsageMeter()
        # Record hourly usage
        meter.record_hour(
            tenant_id="orga-acme",
            device_count=5000,
            eps_avg=120.5,
            storage_bytes=50 * 1024**3,
            reports_generated=2,
            soar_actions=5,
        )
        # Generate monthly billing report
        report = meter.generate_billing_report("orga-acme", "2026-11")
        print(f"Monthly cost: ${report.estimated_cost_usd}")
    """

    def __init__(self):
        self._records: dict[str, list[UsageRecord]] = {}  # tenant_id → [hourly records]

    def record_hour(
        self,
        tenant_id: str,
        device_count: int = 0,
        eps_avg: float = 0.0,
        eps_peak: float = 0.0,
        storage_bytes: int = 0,
        reports_generated: int = 0,
        soar_actions: int = 0,
        alerts_triaged: int = 0,
        topology_scans: int = 0,
    ) -> UsageRecord:
        """Record hourly usage for a tenant."""
        now = time.time()
        hour_start = (now // 3600) * 3600  # round down to hour
        hour_end = hour_start + 3600

        record = UsageRecord(
            tenant_id=tenant_id,
            period_start=hour_start,
            period_end=hour_end,
            device_count=device_count,
            eps_avg=eps_avg,
            eps_peak=eps_peak,
            storage_bytes=storage_bytes,
            reports_generated=reports_generated,
            soar_actions=soar_actions,
            alerts_triaged=alerts_triaged,
            topology_scans=topology_scans,
        )
        self._records.setdefault(tenant_id, []).append(record)
        return record

    def get_records(
        self, tenant_id: str, since: float | None = None, limit: int = 1000
    ) -> list[UsageRecord]:
        """Get usage records for a tenant."""
        records = self._records.get(tenant_id, [])
        if since:
            records = [r for r in records if r.period_start >= since]
        return records[-limit:]

    def generate_billing_report(
        self, tenant_id: str, month: str, tenant_name: str = ""
    ) -> BillingReport:
        """Generate a monthly billing report.

        month format: "2026-11" (YYYY-MM)
        """
        # Parse month to timestamp range
        year, mon = month.split("-")
        start_ts = time.mktime((int(year), int(mon), 1, 0, 0, 0, 0, 0, 0))
        if int(mon) == 12:
            end_ts = time.mktime((int(year) + 1, 1, 1, 0, 0, 0, 0, 0, 0))
        else:
            end_ts = time.mktime((int(year), int(mon) + 1, 1, 0, 0, 0, 0, 0, 0))

        records = [
            r for r in self._records.get(tenant_id, [])
            if start_ts <= r.period_start < end_ts
        ]

        if not records:
            return BillingReport(
                tenant_id=tenant_id, tenant_name=tenant_name, month=month,
            )

        # Calculate aggregates
        device_days = sum(r.device_count for r in records) / 24  # device-hours → device-days
        eps_avg_monthly = sum(r.eps_avg for r in records) / len(records)
        storage_peak = max(r.storage_bytes for r in records)
        reports_count = sum(r.reports_generated for r in records)
        soar_count = sum(r.soar_actions for r in records)
        alerts_count = sum(r.alerts_triaged for r in records)

        # Calculate cost
        # Per-device pricing: $5/device/month
        avg_devices = device_days / 30  # approximate monthly average
        device_cost = avg_devices * PRICING["per_device_per_month"]

        # Storage overage: $0.10/GB over 50GB
        storage_gb = storage_peak / (1024**3)
        if storage_gb > PRICING["included_storage_gb"]:
            storage_cost = (storage_gb - PRICING["included_storage_gb"]) * PRICING["storage_overage_per_gb"]
        else:
            storage_cost = 0.0

        total_cost = device_cost + storage_cost

        return BillingReport(
            tenant_id=tenant_id,
            tenant_name=tenant_name,
            month=month,
            device_days=int(device_days),
            eps_avg_monthly=eps_avg_monthly,
            storage_peak_gb=storage_gb,
            reports_count=reports_count,
            soar_actions_count=soar_count,
            incidents_count=alerts_count,
            estimated_cost_usd=total_cost,
            records=records,
        )

    def list_tenants(self) -> list[str]:
        """List all tenants with usage data."""
        return list(self._records.keys())

    def status(self) -> dict:
        return {
            "tenants_tracked": len(self._records),
            "total_records": sum(len(r) for r in self._records.values()),
            "pricing_model": f"${PRICING['per_device_per_month']}/device/month + ${PRICING['storage_overage_per_gb']}/GB over {PRICING['included_storage_gb']}GB",
        }
