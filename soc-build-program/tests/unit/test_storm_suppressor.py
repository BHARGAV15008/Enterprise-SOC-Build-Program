"""tests.unit.test_storm_suppressor — Alert storm suppression tests."""
from __future__ import annotations

import time

import pytest

from aiops.suppression.storm_suppressor import (
    AlertStormSuppressor, SuppressionRule, SuppressedAlert,
)
from aiops.correlation.engine import AlertEvent


@pytest.fixture
def suppressor():
    """A suppressor with a mock topology lookup."""
    def topology_lookup(device_id):
        if device_id == "core-switch-01":
            return {"server1", "server2", "switch2"}
        return set()
    return AlertStormSuppressor(
        topology_lookup=topology_lookup,
        critical_chokepoints={"core-switch-01"},
        suppression_timeout_s=300,  # 5 min for tests
    )


class TestStormSuppression:
    def test_no_suppression_for_non_critical_device(self, suppressor):
        """A non-critical device failure should NOT trigger suppression."""
        rule = suppressor.on_device_failure("non-critical-switch")
        assert rule is None

    def test_suppression_for_critical_chokepoint(self, suppressor):
        """A critical chokepoint failure should trigger suppression."""
        rule = suppressor.on_device_failure("core-switch-01", reason="ICMP unreachable")
        assert rule is not None
        assert rule.failed_device_id == "core-switch-01"
        assert "server1" in rule.blast_radius
        assert rule.is_active()

    def test_suppress_alert_in_blast_radius(self, suppressor):
        """Alerts from devices in the blast radius should be suppressed."""
        suppressor.on_device_failure("core-switch-01")
        alert = AlertEvent(alert_id="a1", rule_id="WZ-S001", device_id="server1")
        assert suppressor.should_suppress(alert) is True

    def test_suppress_alert_from_failed_device(self, suppressor):
        """Alerts from the failed device itself should also be suppressed."""
        suppressor.on_device_failure("core-switch-01")
        alert = AlertEvent(alert_id="a1", rule_id="WZ-S001", device_id="core-switch-01")
        assert suppressor.should_suppress(alert) is True

    def test_dont_suppress_alert_outside_blast_radius(self, suppressor):
        """Alerts from devices NOT in the blast radius should pass through."""
        suppressor.on_device_failure("core-switch-01")
        alert = AlertEvent(alert_id="a1", rule_id="WZ-S001", device_id="server99")
        assert suppressor.should_suppress(alert) is False

    def test_dont_suppress_critical_security_alerts(self, suppressor):
        """WZ-S010 (LSASS) should NEVER be suppressed, even in blast radius."""
        suppressor.on_device_failure("core-switch-01")
        alert = AlertEvent(alert_id="a1", rule_id="WZ-S010", device_id="server1")
        assert suppressor.should_suppress(alert) is False

    def test_suppress_and_record(self, suppressor):
        """The suppress() method should record the suppressed alert."""
        suppressor.on_device_failure("core-switch-01")
        alert = AlertEvent(alert_id="a1", rule_id="WZ-S001", device_id="server1")
        suppressed = suppressor.suppress(alert)
        assert isinstance(suppressed, SuppressedAlert)
        assert suppressed.alert_id == "a1"
        assert suppressed.device_id == "server1"
        assert "core-switch-01" in suppressed.suppressed_by_rule

    def test_device_recovery_removes_rules(self, suppressor):
        """When a device recovers, its suppression rules should be removed."""
        suppressor.on_device_failure("core-switch-01")
        assert len(suppressor.get_active_rules()) == 1
        removed = suppressor.on_device_recovery("core-switch-01")
        assert len(removed) == 1
        assert len(suppressor.get_active_rules()) == 0

    def test_expired_rules_evicted(self, suppressor):
        """Rules past their expiry should be evicted."""
        # Create a rule with a very short timeout
        suppressor._suppression_timeout = 0  # immediate expiry
        suppressor.on_device_failure("core-switch-01")
        time.sleep(0.1)
        # Should be evicted on the next operation
        active = suppressor.get_active_rules()
        assert len(active) == 0

    def test_status_returns_dict(self, suppressor):
        suppressor.on_device_failure("core-switch-01")
        status = suppressor.status()
        assert "active_rules" in status
        assert status["active_rules"] == 1
        assert "critical_chokepoints" in status
        assert "core-switch-01" in status["critical_chokepoints"]
        assert "stats" in status

    def test_suppressed_alerts_history(self, suppressor):
        """get_suppressed_alerts should return suppressed alert history."""
        suppressor.on_device_failure("core-switch-01")
        alert = AlertEvent(alert_id="a1", rule_id="WZ-S001", device_id="server1")
        suppressor.suppress(alert)
        history = suppressor.get_suppressed_alerts()
        assert len(history) == 1
        assert history[0].alert_id == "a1"
