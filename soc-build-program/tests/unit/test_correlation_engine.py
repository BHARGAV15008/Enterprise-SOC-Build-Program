"""tests.unit.test_correlation_engine — Alert correlation tests."""
from __future__ import annotations

import time

import pytest

from aiops.correlation.engine import AlertCorrelationEngine, AlertEvent, CorrelationGroup
from aiops.correlation.fingerprint import AlertFingerprinter, Fingerprint


class TestAlertFingerprinter:
    def test_same_alert_produces_same_fingerprint(self):
        fp = AlertFingerprinter()
        f1 = fp.fingerprint("WZ-S010", "sw1", "T1003.001", 42.0)
        f2 = fp.fingerprint("WZ-S010", "sw1", "T1003.001", 42.0)
        assert f1.hash == f2.hash

    def test_different_device_produces_different_fingerprint(self):
        fp = AlertFingerprinter()
        f1 = fp.fingerprint("WZ-S010", "sw1", "T1003.001", 42.0)
        f2 = fp.fingerprint("WZ-S010", "sw2", "T1003.001", 42.0)
        assert f1.hash != f2.hash

    def test_metric_bucketing_dedups_similar_values(self):
        """Values within 10% should produce the same metric_hash."""
        fp = AlertFingerprinter(metric_bucket_pct=0.1)
        f1 = fp.fingerprint("WZ-S001", "sw1", "T1078", 42.0)
        f2 = fp.fingerprint("WZ-S001", "sw1", "T1078", 44.0)
        # Both 42 and 44 round to the same bucket (40-50)
        assert f1.metric_hash == f2.metric_hash
        assert f1.hash == f2.hash

    def test_is_duplicate_same_hash_within_window(self):
        fp = AlertFingerprinter()
        f1 = fp.fingerprint("WZ-S010", "sw1", "T1003", 42.0)
        f2 = fp.fingerprint("WZ-S010", "sw1", "T1003", 42.0)
        assert fp.is_duplicate(f1, f2, window_seconds=300)

    def test_is_duplicate_different_hash_not_duplicate(self):
        fp = AlertFingerprinter()
        f1 = fp.fingerprint("WZ-S010", "sw1", "T1003", 42.0)
        f2 = fp.fingerprint("WZ-S011", "sw1", "T1110", 42.0)
        assert not fp.is_duplicate(f1, f2)

    def test_is_related_same_rule_different_metric(self):
        fp = AlertFingerprinter()
        f1 = fp.fingerprint("WZ-S010", "sw1", "T1003", 42.0)
        f2 = fp.fingerprint("WZ-S010", "sw1", "T1003", 99.0)
        assert fp.is_related(f1, f2)

    def test_is_tactic_cluster_different_rule_same_tactic(self):
        fp = AlertFingerprinter()
        f1 = fp.fingerprint("WZ-S010", "sw1", "T1003.001", 42.0)
        f2 = fp.fingerprint("WZ-S011", "sw1", "T1003.002", 42.0)
        # Same tactic prefix (T1003), different rule
        assert fp.is_tactic_cluster(f1, f2)


class TestAlertCorrelationEngine:
    @pytest.fixture
    def engine(self):
        return AlertCorrelationEngine(window_seconds=300, min_group_size=2)

    def test_ingest_single_alert_no_group(self, engine):
        alert = AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1")
        engine.ingest(alert)
        groups = engine.flush()
        assert len(groups) == 0  # need at least 2 for a group

    def test_temporal_correlation_same_device(self, engine):
        """Two alerts on the same device within 5 min should correlate."""
        now = time.time()
        engine.ingest(AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1", timestamp=now))
        engine.ingest(AlertEvent(alert_id="a2", rule_id="WZ-S011", device_id="sw1", timestamp=now + 1))
        groups = engine.flush()
        assert len(groups) == 1
        assert groups[0].root_device == "sw1"
        assert len(groups[0].alerts) == 2

    def test_temporal_correlation_different_devices(self, engine):
        """Two alerts on different devices without topology should NOT correlate (by device)."""
        now = time.time()
        engine.ingest(AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1", timestamp=now))
        engine.ingest(AlertEvent(alert_id="a2", rule_id="WZ-S010", device_id="sw2", timestamp=now + 1))
        groups = engine.flush()
        # Without topology lookup, no correlation across devices
        assert len(groups) == 0

    def test_topology_aware_correlation(self):
        """With topology lookup, alerts on devices in the same blast radius correlate."""
        def topology_lookup(device_id):
            # sw1's blast radius includes sw2 and server1
            if device_id == "sw1":
                return {"sw2", "server1"}
            return set()
        engine = AlertCorrelationEngine(
            window_seconds=300, min_group_size=2,
            topology_lookup=topology_lookup,
        )
        now = time.time()
        engine.ingest(AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1", timestamp=now))
        engine.ingest(AlertEvent(alert_id="a2", rule_id="WZ-S011", device_id="sw2", timestamp=now + 1))
        groups = engine.flush()
        assert len(groups) >= 1
        assert any(g.root_device == "sw1" for g in groups)

    def test_tactic_correlation(self, engine):
        """Alerts with the same MITRE tactic across devices should cluster."""
        now = time.time()
        engine.ingest(AlertEvent(
            alert_id="a1", rule_id="WZ-S010", device_id="sw1",
            mitre_tactic="credential_access", timestamp=now
        ))
        engine.ingest(AlertEvent(
            alert_id="a2", rule_id="WZ-S011", device_id="sw2",
            mitre_tactic="credential_access", timestamp=now + 1
        ))
        groups = engine.flush()
        # Should form a tactic cluster
        assert len(groups) >= 1

    def test_old_alerts_evicted(self, engine):
        """Alerts older than the window should be evicted on flush."""
        old_time = time.time() - 400  # 400s ago, beyond 5-min window
        engine.ingest(AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1", timestamp=old_time))
        engine.ingest(AlertEvent(alert_id="a2", rule_id="WZ-S011", device_id="sw1", timestamp=old_time))
        groups = engine.flush()
        # Old alerts should be evicted
        assert len(groups) == 0

    def test_correlation_score_increases_with_proximity(self, engine):
        """Alerts closer in time should have a higher correlation score."""
        now = time.time()
        # Two alerts very close in time (1s apart)
        engine.ingest(AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1", timestamp=now))
        engine.ingest(AlertEvent(alert_id="a2", rule_id="WZ-S011", device_id="sw1", timestamp=now + 1))
        groups = engine.flush()
        assert len(groups) == 1
        assert groups[0].correlation_score > 0.5  # high score due to temporal proximity

    def test_correlation_group_serializes(self, engine):
        now = time.time()
        engine.ingest(AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1", timestamp=now))
        engine.ingest(AlertEvent(alert_id="a2", rule_id="WZ-S011", device_id="sw1", timestamp=now + 1))
        groups = engine.flush()
        d = groups[0].to_dict()
        assert "group_id" in d
        assert d["alert_count"] == 2
        assert "alerts" in d
        assert d["status"] == "open"

    def test_engine_status(self, engine):
        now = time.time()
        engine.ingest(AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="sw1", timestamp=now))
        status = engine.status()
        assert status["buffered_alerts"] == 1
        assert status["window_seconds"] == 300
