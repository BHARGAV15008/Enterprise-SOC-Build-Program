"""tests.unit.test_governance_incidents — Parent incident grouping tests."""
from __future__ import annotations

import time

import pytest

from governance.incidents.manager import (
    IncidentManager, ParentIncident, IncidentStatus, IncidentSeverity,
)
from aiops.correlation.engine import AlertEvent, CorrelationGroup


@pytest.fixture
def mgr():
    return IncidentManager()


@pytest.fixture
def correlation_group():
    """A mock correlation group with 5 alerts (simulating a storm)."""
    group = CorrelationGroup(group_id="grp-1", correlation_score=0.9)
    group.alerts = [
        AlertEvent(alert_id="a1", rule_id="WZ-S001", device_id="server1", severity="medium"),
        AlertEvent(alert_id="a2", rule_id="WZ-S002", device_id="server2", severity="high"),
        AlertEvent(alert_id="a3", rule_id="WZ-S003", device_id="server3", severity="medium"),
        AlertEvent(alert_id="a4", rule_id="WZ-S004", device_id="switch1", severity="low"),
        AlertEvent(alert_id="a5", rule_id="WZ-S005", device_id="switch2", severity="medium"),
    ]
    return group


class TestIncidentCreation:
    def test_create_from_correlation(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-switch-01",
            symptom="Device unreachable",
            tenant_id="org-a",
        )
        assert isinstance(incident, ParentIncident)
        assert incident.status == IncidentStatus.OPEN
        assert incident.severity == IncidentSeverity.HIGH
        assert incident.root_cause_device == "core-switch-01"
        assert incident.child_alert_count == 5
        assert len(incident.blast_radius) == 5  # 5 unique devices

    def test_create_from_single_alert(self, mgr):
        incident = mgr.create_from_alert(
            alert_id="a1", rule_id="WZ-S010",
            device_id="server1", severity="critical",
            description="LSASS access detected",
            tenant_id="org-a",
        )
        assert incident.severity == IncidentSeverity.CRITICAL
        assert incident.child_alert_count == 1
        assert incident.child_alerts[0].suppressed is False  # single-alert not suppressed


class TestAlertSuppression:
    def test_should_suppress_child_alert(self, mgr, correlation_group):
        """Child alerts of an active incident should be suppressed."""
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-switch-01",
            symptom="failure",
        )
        # All child alerts should be suppressed
        for alert in correlation_group.alerts:
            assert mgr.should_suppress_alert(alert.alert_id) is True

    def test_should_not_suppress_unlinked_alert(self, mgr):
        """Alerts not linked to any incident should NOT be suppressed."""
        assert mgr.should_suppress_alert("unlinked-alert") is False

    def test_should_not_suppress_after_incident_resolved(self, mgr, correlation_group):
        """After an incident is resolved, child alerts should NOT be suppressed."""
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-switch-01",
        )
        mgr.resolve(incident.incident_id, resolved_by="analyst1")
        # Now child alerts should NOT be suppressed (incident is resolved)
        assert mgr.should_suppress_alert(correlation_group.alerts[0].alert_id) is False


class TestLinkAlert:
    def test_link_alert_to_existing_incident(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-switch-01",
        )
        mgr.link_alert(
            incident_id=incident.incident_id,
            alert_id="a-late", rule_id="WZ-S006",
            device_id="server6", severity="medium",
        )
        updated = mgr.get_incident(incident.incident_id)
        assert updated.child_alert_count == 6
        assert "server6" in updated.blast_radius

    def test_link_to_nonexistent_incident_returns_false(self, mgr):
        assert mgr.link_alert("nonexistent", "a1", "r1", "d1") is False


class TestIncidentLifecycle:
    def test_acknowledge_open_incident(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-sw",
        )
        success = mgr.acknowledge(incident.incident_id, acknowledged_by="analyst1")
        assert success is True
        updated = mgr.get_incident(incident.incident_id)
        assert updated.status == IncidentStatus.ACKNOWLEDGED
        assert updated.acknowledged_by == "analyst1"

    def test_acknowledge_non_open_returns_false(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-sw",
        )
        mgr.acknowledge(incident.incident_id, "analyst1")
        # Can't acknowledge again
        success = mgr.acknowledge(incident.incident_id, "analyst2")
        assert success is False

    def test_resolve_incident(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-sw",
        )
        mgr.acknowledge(incident.incident_id, "analyst1")
        success = mgr.resolve(incident.incident_id, resolved_by="analyst1", resolution_note="Fixed")
        assert success is True
        updated = mgr.get_incident(incident.incident_id)
        assert updated.status == IncidentStatus.RESOLVED
        assert updated.resolution_note == "Fixed"
        assert updated.resolved_at is not None

    def test_auto_resolve(self, mgr, correlation_group):
        """Auto-resolve when root cause device recovers."""
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-sw",
        )
        success = mgr.auto_resolve(incident.incident_id)
        assert success is True
        assert mgr.get_incident(incident.incident_id).status == IncidentStatus.RESOLVED

    def test_close_resolved_incident(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-sw",
        )
        mgr.resolve(incident.incident_id, "analyst1")
        success = mgr.close(incident.incident_id, closed_by="manager1", note="Post-incident review complete")
        assert success is True
        assert mgr.get_incident(incident.incident_id).status == IncidentStatus.CLOSED

    def test_mark_false_positive(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(
            group=correlation_group,
            root_cause_device="core-sw",
        )
        success = mgr.mark_false_positive(incident.incident_id, marked_by="analyst1", reason="Maintenance window")
        assert success is True
        assert mgr.get_incident(incident.incident_id).status == IncidentStatus.FALSE_POSITIVE


class TestIncidentQueries:
    def test_list_incidents_by_status(self, mgr, correlation_group):
        inc1 = mgr.create_from_correlation(group=correlation_group, root_cause_device="sw1")
        inc2 = mgr.create_from_correlation(group=correlation_group, root_cause_device="sw2")
        mgr.resolve(inc1.incident_id, "analyst1")
        open_incidents = mgr.list_incidents(status=IncidentStatus.OPEN)
        resolved_incidents = mgr.list_incidents(status=IncidentStatus.RESOLVED)
        assert len(open_incidents) == 1
        assert len(resolved_incidents) == 1

    def test_list_incidents_by_tenant(self, mgr, correlation_group):
        mgr.create_from_correlation(group=correlation_group, root_cause_device="sw1", tenant_id="org-a")
        mgr.create_from_correlation(group=correlation_group, root_cause_device="sw2", tenant_id="org-b")
        org_a = mgr.list_incidents(tenant_id="org-a")
        assert len(org_a) == 1

    def test_get_active_incident_for_device(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(group=correlation_group, root_cause_device="core-sw")
        active = mgr.get_active_incident_for_device("core-sw")
        assert active is not None
        assert active.incident_id == incident.incident_id

    def test_get_active_incident_returns_none_for_resolved(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(group=correlation_group, root_cause_device="core-sw")
        mgr.resolve(incident.incident_id, "analyst1")
        assert mgr.get_active_incident_for_device("core-sw") is None


class TestNoiseReduction:
    def test_noise_reduction_stats(self, mgr, correlation_group):
        """5 alerts in one incident = 80% noise reduction (SOC sees 1, not 5)."""
        mgr.create_from_correlation(group=correlation_group, root_cause_device="core-sw")
        stats = mgr.get_noise_reduction_stats()
        assert stats["total_incidents"] == 1
        assert stats["total_child_alerts"] == 5
        assert stats["total_suppressed"] == 5
        assert stats["noise_reduction_pct"] == 80.0  # (5-1)/5 * 100

    def test_noise_reduction_with_multiple_incidents(self, mgr, correlation_group):
        """Multiple incidents each suppressing 5 alerts = 80% reduction."""
        mgr.create_from_correlation(group=correlation_group, root_cause_device="sw1")
        mgr.create_from_correlation(group=correlation_group, root_cause_device="sw2")
        stats = mgr.get_noise_reduction_stats()
        assert stats["total_incidents"] == 2
        assert stats["total_child_alerts"] == 10
        assert stats["noise_reduction_pct"] == 80.0  # (10-2)/10 * 100

    def test_noise_reduction_zero_when_no_incidents(self, mgr):
        stats = mgr.get_noise_reduction_stats()
        assert stats["noise_reduction_pct"] == 0.0


class TestSerialization:
    def test_incident_to_dict(self, mgr, correlation_group):
        incident = mgr.create_from_correlation(group=correlation_group, root_cause_device="core-sw")
        d = incident.to_dict()
        assert d["incident_id"] == incident.incident_id
        assert d["child_alert_count"] == 5
        assert d["status"] == "open"
        assert d["is_active"] is True
        assert "child_alerts" in d
        assert len(d["child_alerts"]) == 5
        # Verify child alerts are serialized without the actual secret
        for child in d["child_alerts"]:
            assert "alert_id" in child
            assert "suppressed" in child

    def test_status_returns_dict(self, mgr, correlation_group):
        mgr.create_from_correlation(group=correlation_group, root_cause_device="sw1")
        status = mgr.status()
        assert "total_incidents" in status
        assert "active_incidents" in status
        assert "by_status" in status
        assert "noise_reduction" in status
