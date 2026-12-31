"""tests.unit.test_dedup — Alert deduplication tests."""
from __future__ import annotations

import time

import pytest

from aiops.dedup.deduplicator import AlertDeduplicator, DedupAction, DedupResult
from aiops.correlation.engine import AlertEvent
from aiops.correlation.fingerprint import AlertFingerprinter


@pytest.fixture
def deduper():
    return AlertDeduplicator(window_seconds=300)


class TestAlertDeduplicator:
    def test_first_alert_passes_through(self, deduper):
        alert = AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1",
                           mitre_technique="T1003.001", metric_value=42.0)
        result = deduper.check(alert)
        assert result.action == DedupAction.PASS

    def test_exact_duplicate_suppressed(self, deduper):
        """Same fingerprint within 5 min = SUPPRESS_DUPLICATE."""
        now = time.time()
        alert1 = AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1",
                             mitre_technique="T1003.001", metric_value=42.0, timestamp=now)
        alert2 = AlertEvent(alert_id="a2", rule_id="WZ-S010", device_id="sw1",
                             mitre_technique="T1003.001", metric_value=42.0, timestamp=now + 1)
        deduper.check(alert1)
        result = deduper.check(alert2)
        assert result.action == DedupAction.SUPPRESS_DUPLICATE
        assert result.dedup_count == 2

    def test_different_device_not_deduped(self, deduper):
        """Same rule, different device = NOT duplicate."""
        now = time.time()
        alert1 = AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1",
                             metric_value=42.0, timestamp=now)
        alert2 = AlertEvent(alert_id="a2", rule_id="WZ-S010", device_id="sw2",
                             metric_value=42.0, timestamp=now + 1)
        deduper.check(alert1)
        result = deduper.check(alert2)
        assert result.action == DedupAction.PASS

    def test_related_alerts_grouped(self, deduper):
        """Same rule+device, different metric bucket = GROUP_RELATED."""
        now = time.time()
        alert1 = AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1",
                             metric_value=42.0, timestamp=now)
        alert2 = AlertEvent(alert_id="a2", rule_id="WZ-S010", device_id="sw1",
                             metric_value=99.0, timestamp=now + 1)
        deduper.check(alert1)
        result = deduper.check(alert2)
        assert result.action == DedupAction.GROUP_RELATED
        assert result.group_key is not None

    def test_tactic_cluster(self, deduper):
        """Different rule, same MITRE tactic on same device = GROUP_TACTIC."""
        now = time.time()
        alert1 = AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1",
                             mitre_technique="T1003.001", metric_value=42.0, timestamp=now)
        alert2 = AlertEvent(alert_id="a2", rule_id="WZ-S011", device_id="sw1",
                             mitre_technique="T1003.002", metric_value=42.0, timestamp=now + 1)
        deduper.check(alert1)
        result = deduper.check(alert2)
        assert result.action == DedupAction.GROUP_TACTIC

    def test_old_alerts_evicted(self, deduper):
        """Alerts older than the window should not trigger dedup."""
        old_time = time.time() - 400
        alert1 = AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1",
                             metric_value=42.0, timestamp=old_time)
        alert2 = AlertEvent(alert_id="a2", rule_id="WZ-S010", device_id="sw1",
                             metric_value=42.0, timestamp=time.time())
        deduper.check(alert1)
        result = deduper.check(alert2)
        # The old alert should have been evicted, so a2 is not a duplicate
        assert result.action == DedupAction.PASS

    def test_dedup_count_increments(self, deduper):
        """Multiple duplicates should increment the count."""
        now = time.time()
        for i in range(5):
            alert = AlertEvent(
                alert_id=f"a{i}", rule_id="WZ-S010", device_id="sw1",
                metric_value=42.0, timestamp=now + i,
            )
            result = deduper.check(alert)
            if i == 0:
                assert result.action == DedupAction.PASS
                assert result.dedup_count == 1
            else:
                assert result.action == DedupAction.SUPPRESS_DUPLICATE
                assert result.dedup_count == i + 1

    def test_reduction_stats(self, deduper):
        """After dedup, the reduction stats should show suppressed count."""
        now = time.time()
        for i in range(10):
            alert = AlertEvent(
                alert_id=f"a{i}", rule_id="WZ-S010", device_id="sw1",
                metric_value=42.0, timestamp=now + i * 0.1,
            )
            deduper.check(alert)
        stats = deduper.get_reduction_stats()
        assert stats["total_alerts_seen"] == 10
        assert stats["unique_fingerprints"] == 1
        assert stats["suppressed_count"] == 9
        assert stats["reduction_pct"] == 90.0

    def test_status(self, deduper):
        now = time.time()
        deduper.check(AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1", timestamp=now))
        status = deduper.status()
        assert "window_seconds" in status
        assert status["tracked_fingerprints"] == 1

    def test_dedup_result_serializes(self, deduper):
        alert = AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1")
        result = deduper.check(alert)
        d = result.to_dict()
        assert d["action"] == "PASS"
        assert d["alert_id"] == "a1"
