"""governance.incidents.manager — Parent incident grouping + lifecycle management.

Converts correlation groups (from Phase 3 AIOps) into formal Parent
Incidents. Each incident:
  - Has a root cause device + symptom
  - Links all downstream alerts as "child alerts"
  - Suppresses child alert notifications (parent gets paged, not children)
  - Tracks status: open → acknowledged → resolved → closed
  - Auto-closes when the root cause device recovers

Usage:
    mgr = IncidentManager()
    # When a correlation group fires:
    incident = mgr.create_from_correlation(
        group=correlation_group,
        root_cause_device="core-switch-01",
        symptom="Device unreachable",
    )
    # SOC acknowledges:
    mgr.acknowledge(incident.incident_id, acknowledged_by="analyst1")
    # When root cause recovers:
    mgr.auto_resolve(incident.incident_id)
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class IncidentStatus(str, Enum):
    OPEN = "open"                     # just created, not yet acknowledged
    ACKNOWLEDGED = "acknowledged"     # SOC analyst has seen it
    INVESTIGATING = "investigating"  # actively being investigated
    RESOLVED = "resolved"             # root cause fixed
    CLOSED = "closed"                # post-incident review complete
    FALSE_POSITIVE = "false_positive"  # was not a real incident


class IncidentSeverity(str, Enum):
    CRITICAL = "critical"             # active intrusion or major outage
    HIGH = "high"                     # confirmed malicious activity
    MEDIUM = "medium"                 # suspicious activity
    LOW = "low"                       # informational
    INFO = "info"                     # baseline anomaly


@dataclass
class ChildAlert:
    """An alert linked to a parent incident."""
    alert_id: str
    rule_id: str
    device_id: str
    severity: str
    description: str = ""
    timestamp: float = field(default_factory=time.time)
    suppressed: bool = True           # child alerts are suppressed (parent is paged instead)


@dataclass
class ParentIncident:
    """A parent incident grouping multiple correlated alerts."""
    incident_id: str
    title: str
    severity: IncidentSeverity
    status: IncidentStatus = IncidentStatus.OPEN
    root_cause_device: str = ""
    root_cause_metric: str | None = None
    symptom: str = ""
    blast_radius: list[str] = field(default_factory=list)  # affected device IDs
    child_alerts: list[ChildAlert] = field(default_factory=list)
    correlation_group_id: str | None = None
    tenant_id: str = ""
    created_at: float = field(default_factory=time.time)
    acknowledged_at: float | None = None
    acknowledged_by: str | None = None
    resolved_at: float | None = None
    resolved_by: str | None = None
    resolution_note: str = ""
    rca_incident_id: str | None = None  # link to Phase 3 RCA report

    @property
    def child_alert_count(self) -> int:
        return len(self.child_alerts)

    @property
    def is_active(self) -> bool:
        return self.status in (IncidentStatus.OPEN, IncidentStatus.ACKNOWLEDGED, IncidentStatus.INVESTIGATING)

    @property
    def duration_seconds(self) -> float:
        end = self.resolved_at or time.time()
        return end - self.created_at

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "title": self.title,
            "severity": self.severity.value,
            "status": self.status.value,
            "root_cause_device": self.root_cause_device,
            "root_cause_metric": self.root_cause_metric,
            "symptom": self.symptom,
            "blast_radius": self.blast_radius,
            "child_alert_count": self.child_alert_count,
            "child_alerts": [
                {
                    "alert_id": a.alert_id, "rule_id": a.rule_id,
                    "device_id": a.device_id, "severity": a.severity,
                    "description": a.description, "suppressed": a.suppressed,
                }
                for a in self.child_alerts
            ],
            "correlation_group_id": self.correlation_group_id,
            "tenant_id": self.tenant_id,
            "created_at": self.created_at,
            "acknowledged_at": self.acknowledged_at,
            "acknowledged_by": self.acknowledged_by,
            "resolved_at": self.resolved_at,
            "resolved_by": self.resolved_by,
            "resolution_note": self.resolution_note,
            "rca_incident_id": self.rca_incident_id,
            "duration_seconds": round(self.duration_seconds, 1),
            "is_active": self.is_active,
        }


class IncidentManager:
    """Manages parent incident lifecycle.

    Key behaviors:
      1. create_from_correlation(): Converts a Phase 3 CorrelationGroup into a ParentIncident
      2. link_alert(): Adds a downstream alert to an existing incident (suppressed)
      3. acknowledge(): SOC analyst acknowledges the incident
      4. auto_resolve(): Automatically resolves when root cause recovers
      5. suppress_child_notifications(): Returns True if an alert should NOT be paged
    """

    def __init__(self):
        self._incidents: dict[str, ParentIncident] = {}
        self._active_by_device: dict[str, str] = {}  # root_device → incident_id
        self._alert_to_incident: dict[str, str] = {}   # alert_id → incident_id

    def create_from_correlation(
        self,
        group: Any,                        # CorrelationGroup from Phase 3
        root_cause_device: str,
        symptom: str = "Device failure",
        tenant_id: str = "",
        severity: IncidentSeverity = IncidentSeverity.HIGH,
        title: str | None = None,
    ) -> ParentIncident:
        """Create a parent incident from a correlation group.

        All alerts in the correlation group become child alerts of this incident.
        Their notifications are suppressed (the parent is paged instead).
        """
        incident_id = f"inc-{uuid.uuid4().hex[:10]}"

        # Build child alerts from the correlation group
        child_alerts: list[ChildAlert] = []
        blast_radius: list[str] = []
        if hasattr(group, "alerts"):
            for alert in group.alerts:
                child = ChildAlert(
                    alert_id=alert.alert_id,
                    rule_id=alert.rule_id,
                    device_id=alert.device_id,
                    severity=getattr(alert, "severity", "medium"),
                    description=getattr(alert, "description", ""),
                    suppressed=True,
                )
                child_alerts.append(child)
                if alert.device_id not in blast_radius:
                    blast_radius.append(alert.device_id)
                self._alert_to_incident[alert.alert_id] = incident_id

        # Determine title
        if not title:
            title = f"Root cause: {root_cause_device} — {symptom}"

        incident = ParentIncident(
            incident_id=incident_id,
            title=title,
            severity=severity,
            root_cause_device=root_cause_device,
            symptom=symptom,
            blast_radius=blast_radius,
            child_alerts=child_alerts,
            correlation_group_id=getattr(group, "group_id", None),
            tenant_id=tenant_id,
        )

        self._incidents[incident_id] = incident
        self._active_by_device[root_cause_device] = incident_id

        return incident

    def create_from_alert(
        self,
        alert_id: str,
        rule_id: str,
        device_id: str,
        severity: str = "high",
        description: str = "",
        tenant_id: str = "",
    ) -> ParentIncident:
        """Create a single-alert incident (no correlation group).

        Used for Critical-severity alerts that don't have a correlation group.
        """
        incident_id = f"inc-{uuid.uuid4().hex[:10]}"
        child = ChildAlert(
            alert_id=alert_id,
            rule_id=rule_id,
            device_id=device_id,
            severity=severity,
            description=description,
            suppressed=False,  # single-alert incidents are NOT suppressed
        )
        incident = ParentIncident(
            incident_id=incident_id,
            title=f"{rule_id} on {device_id}: {description}"[:120],
            severity=IncidentSeverity.CRITICAL if severity == "critical" else IncidentSeverity.HIGH,
            root_cause_device=device_id,
            symptom=description,
            child_alerts=[child],
            tenant_id=tenant_id,
        )
        self._incidents[incident_id] = incident
        self._alert_to_incident[alert_id] = incident_id
        return incident

    def link_alert(
        self, incident_id: str, alert_id: str, rule_id: str,
        device_id: str, severity: str = "medium", description: str = "",
    ) -> bool:
        """Link a downstream alert to an existing incident (suppressed)."""
        incident = self._incidents.get(incident_id)
        if incident is None:
            return False
        child = ChildAlert(
            alert_id=alert_id,
            rule_id=rule_id,
            device_id=device_id,
            severity=severity,
            description=description,
            suppressed=True,
        )
        incident.child_alerts.append(child)
        if device_id not in incident.blast_radius:
            incident.blast_radius.append(device_id)
        self._alert_to_incident[alert_id] = incident_id
        return True

    def should_suppress_alert(self, alert_id: str) -> bool:
        """Check if an alert should be suppressed (it's a child of an active incident).

        Returns True if the alert is a child of an active incident (don't page).
        Returns False if the alert should be paged normally.
        """
        incident_id = self._alert_to_incident.get(alert_id)
        if not incident_id:
            return False
        incident = self._incidents.get(incident_id)
        if not incident or not incident.is_active:
            return False
        # Check if this specific alert is marked as suppressed
        for child in incident.child_alerts:
            if child.alert_id == alert_id:
                return child.suppressed
        return False

    def acknowledge(self, incident_id: str, acknowledged_by: str) -> bool:
        """Acknowledge an incident."""
        incident = self._incidents.get(incident_id)
        if incident is None:
            return False
        if incident.status != IncidentStatus.OPEN:
            return False  # can only acknowledge OPEN incidents
        incident.status = IncidentStatus.ACKNOWLEDGED
        incident.acknowledged_at = time.time()
        incident.acknowledged_by = acknowledged_by
        return True

    def start_investigation(self, incident_id: str) -> bool:
        """Mark an incident as being actively investigated."""
        incident = self._incidents.get(incident_id)
        if incident is None:
            return False
        if incident.status not in (IncidentStatus.OPEN, IncidentStatus.ACKNOWLEDGED):
            return False
        incident.status = IncidentStatus.INVESTIGATING
        return True

    def resolve(
        self, incident_id: str, resolved_by: str, resolution_note: str = ""
    ) -> bool:
        """Manually resolve an incident."""
        incident = self._incidents.get(incident_id)
        if incident is None:
            return False
        if not incident.is_active:
            return False
        incident.status = IncidentStatus.RESOLVED
        incident.resolved_at = time.time()
        incident.resolved_by = resolved_by
        incident.resolution_note = resolution_note
        # Remove from active device map
        self._active_by_device.pop(incident.root_cause_device, None)
        return True

    def auto_resolve(self, incident_id: str) -> bool:
        """Auto-resolve an incident when the root cause device recovers.

        Called by the topology worker when a device transitions from down → up.
        """
        incident = self._incidents.get(incident_id)
        if incident is None or not incident.is_active:
            return False
        incident.status = IncidentStatus.RESOLVED
        incident.resolved_at = time.time()
        incident.resolved_by = "auto-resolver"
        incident.resolution_note = "Auto-resolved: root cause device recovered."
        self._active_by_device.pop(incident.root_cause_device, None)
        return True

    def close(self, incident_id: str, closed_by: str, note: str = "") -> bool:
        """Close an incident (post-incident review complete)."""
        incident = self._incidents.get(incident_id)
        if incident is None:
            return False
        if incident.status != IncidentStatus.RESOLVED:
            return False
        incident.status = IncidentStatus.CLOSED
        incident.resolution_note = note or incident.resolution_note
        return True

    def mark_false_positive(self, incident_id: str, marked_by: str, reason: str = "") -> bool:
        """Mark an incident as a false positive."""
        incident = self._incidents.get(incident_id)
        if incident is None:
            return False
        incident.status = IncidentStatus.FALSE_POSITIVE
        incident.resolved_at = time.time()
        incident.resolved_by = marked_by
        incident.resolution_note = f"False positive: {reason}"
        self._active_by_device.pop(incident.root_cause_device, None)
        return True

    def get_incident(self, incident_id: str) -> ParentIncident | None:
        return self._incidents.get(incident_id)

    def list_incidents(
        self,
        status: IncidentStatus | None = None,
        tenant_id: str | None = None,
        root_device: str | None = None,
        limit: int = 100,
    ) -> list[ParentIncident]:
        """List incidents with optional filters."""
        result = list(self._incidents.values())
        if status:
            result = [i for i in result if i.status == status]
        if tenant_id:
            result = [i for i in result if i.tenant_id == tenant_id]
        if root_device:
            result = [i for i in result if i.root_cause_device == root_device]
        result.sort(key=lambda i: i.created_at, reverse=True)
        return result[:limit]

    def get_active_incident_for_device(self, device_id: str) -> ParentIncident | None:
        """Get the active incident for a device (if any)."""
        incident_id = self._active_by_device.get(device_id)
        if not incident_id:
            return None
        incident = self._incidents.get(incident_id)
        if incident and incident.is_active:
            return incident
        return None

    def get_suppressed_alert_count(self, incident_id: str) -> int:
        """Count how many alerts are suppressed by this incident."""
        incident = self._incidents.get(incident_id)
        if incident is None:
            return 0
        return sum(1 for a in incident.child_alerts if a.suppressed)

    def get_noise_reduction_stats(self) -> dict:
        """Calculate how many alerts were suppressed (noise reduction)."""
        total_child = sum(len(i.child_alerts) for i in self._incidents.values())
        total_suppressed = sum(
            sum(1 for a in i.child_alerts if a.suppressed)
            for i in self._incidents.values()
        )
        total_incidents = len(self._incidents)
        if total_child == 0:
            reduction_pct = 0.0
        else:
            # Without incident grouping, SOC would see `total_child` alerts.
            # With grouping, SOC sees `total_incidents` incidents.
            reduction_pct = ((total_child - total_incidents) / total_child) * 100
        return {
            "total_incidents": total_incidents,
            "total_child_alerts": total_child,
            "total_suppressed": total_suppressed,
            "alerts_soc_would_see_without_grouping": total_child,
            "alerts_soc_actually_sees": total_incidents,
            "noise_reduction_pct": round(reduction_pct, 1),
        }

    def status(self) -> dict:
        active = [i for i in self._incidents.values() if i.is_active]
        return {
            "total_incidents": len(self._incidents),
            "active_incidents": len(active),
            "by_status": {
                s.value: sum(1 for i in self._incidents.values() if i.status == s)
                for s in IncidentStatus
            },
            "noise_reduction": self.get_noise_reduction_stats(),
        }
