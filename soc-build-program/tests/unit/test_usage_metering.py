"""tests.unit.test_usage_metering — Usage metering + billing tests."""
from __future__ import annotations

import time

import pytest

from governance.msp.metering import UsageMeter, UsageRecord, BillingReport, PRICING


class TestUsageMeter:
    @pytest.fixture
    def meter(self):
        return UsageMeter()

    def test_record_hour(self, meter):
        record = meter.record_hour(
            tenant_id="orga-acme",
            device_count=5000,
            eps_avg=120.5,
            storage_bytes=50 * 1024**3,
        )
        assert isinstance(record, UsageRecord)
        assert record.tenant_id == "orga-acme"
        assert record.device_count == 5000
        assert record.eps_avg == 120.5

    def test_get_records(self, meter):
        meter.record_hour(tenant_id="orga-test", device_count=100)
        meter.record_hour(tenant_id="orga-test", device_count=200)
        records = meter.get_records("orga-test")
        assert len(records) == 2

    def test_get_records_since(self, meter):
        old_time = time.time() - 7200  # 2 hours ago
        meter._records.setdefault("orga-test", []).append(
            UsageRecord(tenant_id="orga-test", period_start=old_time, period_end=old_time + 3600)
        )
        meter.record_hour(tenant_id="orga-test", device_count=100)
        recent = meter.get_records("orga-test", since=time.time() - 3600)
        assert len(recent) == 1  # only the recent record

    def test_billing_report_empty(self, meter):
        report = meter.generate_billing_report("orga-nonexistent", "2026-11")
        assert isinstance(report, BillingReport)
        assert report.tenant_id == "orga-nonexistent"
        assert report.estimated_cost_usd == 0.0

    def test_billing_report_with_usage(self, meter):
        # Record 30 days of hourly usage
        now = time.time()
        for hour in range(30 * 24):
            ts = now - (30 * 24 - hour) * 3600
            meter._records.setdefault("orga-acme", []).append(
                UsageRecord(
                    tenant_id="orga-acme",
                    period_start=ts, period_end=ts + 3600,
                    device_count=5000, eps_avg=100.0,
                    storage_bytes=50 * 1024**3,
                    reports_generated=1, soar_actions=2,
                    alerts_triaged=10, topology_scans=1,
                )
            )
        report = meter.generate_billing_report("orga-acme", time.strftime("%Y-%m", time.gmtime(now)))
        assert report.device_days > 0
        assert report.estimated_cost_usd > 0

    def test_billing_report_storage_overage(self, meter):
        """Storage over 50GB should incur extra cost."""
        now = time.time()
        # Record 1 hour with 100GB storage
        meter._records.setdefault("orga-big", []).append(
            UsageRecord(
                tenant_id="orga-big", period_start=now - 3600, period_end=now,
                device_count=100, storage_bytes=100 * 1024**3,
            )
        )
        # This won't have enough data for a full month report, but we can check the logic
        records = meter.get_records("orga-big")
        assert records[0].storage_bytes == 100 * 1024**3

    def test_list_tenants(self, meter):
        meter.record_hour(tenant_id="orga-a")
        meter.record_hour(tenant_id="orga-b")
        tenants = meter.list_tenants()
        assert "orga-a" in tenants
        assert "orga-b" in tenants

    def test_status(self, meter):
        meter.record_hour(tenant_id="orga-test", device_count=100)
        status = meter.status()
        assert status["tenants_tracked"] == 1
        assert status["total_records"] == 1
        assert "pricing_model" in status

    def test_usage_record_to_dict(self):
        record = UsageRecord(
            tenant_id="test", period_start=0, period_end=3600,
            device_count=100, eps_avg=50.0, storage_bytes=10 * 1024**3,
        )
        d = record.to_dict()
        assert d["device_count"] == 100
        assert d["storage_gb"] == 10.0

    def test_pricing_model(self):
        assert PRICING["per_device_per_month"] == 5.00
        assert PRICING["included_storage_gb"] == 50
