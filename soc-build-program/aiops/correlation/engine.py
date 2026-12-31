"""aiops.correlation.engine — Temporal + topology-aware alert correlation engine.

Groups alerts that fire within a 5-minute window and share:
  - Same device (temporal correlation)
  - Topology proximity (devices in the same blast radius)
  - Same MITRE tactic (attribute match)

Produces CorrelationGroups with a correlation score (0.0 to 1.0).
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from .fingerprint import AlertFingerprinter, Fingerprint


@dataclass
class AlertEvent:
    """A single alert event entering the correlation engine."""
    alert_id: str
    rule_id: str
    device_id: str
    mitre_technique: str = ""
    mitre_tactic: str = ""
    severity: str = "medium"             # low | medium | high | critical
    source_ip: str | None = None
    metric_value: float | None = None
    timestamp: float = field(default_factory=time.time)
    description: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "alert_id": self.alert_id,
            "rule_id": self.rule_id,
            "device_id": self.device_id,
            "mitre_technique": self.mitre_technique,
            "mitre_tactic": self.mitre_tactic,
            "severity": self.severity,
            "source_ip": self.source_ip,
            "metric_value": self.metric_value,
            "timestamp": self.timestamp,
            "description": self.description,
        }


@dataclass
class CorrelationGroup:
    """A group of correlated alerts."""
    group_id: str
    alerts: list[AlertEvent] = field(default_factory=list)
    correlation_score: float = 0.0
    root_device: str | None = None
    root_alert_id: str | None = None
    created_at: float = field(default_factory=time.time)
    status: str = "open"                  # open | acknowledged | closed

    def to_dict(self) -> dict:
        return {
            "group_id": self.group_id,
            "alert_count": len(self.alerts),
            "correlation_score": round(self.correlation_score, 4),
            "root_device": self.root_device,
            "root_alert_id": self.root_alert_id,
            "created_at": self.created_at,
            "status": self.status,
            "alerts": [a.to_dict() for a in self.alerts],
        }


class AlertCorrelationEngine:
    """Correlates alerts by temporal proximity, topology, and attributes.

    Usage:
        engine = AlertCorrelationEngine()
        # Feed alerts as they fire
        engine.ingest(alert1)
        engine.ingest(alert2)
        # Get correlated groups (flushes the current window)
        groups = engine.flush()
        for group in groups:
            if group.correlation_score > 0.7:
                open_thehive_case(group)
    """

    def __init__(
        self,
        window_seconds: int = 300,          # 5-minute sliding window
        min_group_size: int = 2,             # need at least 2 alerts to form a group
        topology_lookup: Any | None = None,  # callable(device_id) → set of neighbor device_ids
        fingerprinter: AlertFingerprinter | None = None,
    ):
        self.window_seconds = window_seconds
        self.min_group_size = min_group_size
        self._topology_lookup = topology_lookup
        self._fingerprinter = fingerprinter or AlertFingerprinter()
        self._buffer: list[AlertEvent] = []
        self._fingerprints: dict[str, Fingerprint] = {}  # alert_id → fingerprint

    def ingest(self, alert: AlertEvent) -> None:
        """Add an alert to the correlation buffer."""
        self._buffer.append(alert)
        # Compute and store fingerprint
        fp = self._fingerprinter.fingerprint(
            rule_id=alert.rule_id,
            device_id=alert.device_id,
            mitre_technique=alert.mitre_technique,
            metric_value=alert.metric_value,
        )
        self._fingerprints[alert.alert_id] = fp

    def flush(self) -> list[CorrelationGroup]:
        """Process the current buffer and return correlated groups.

        Evicts alerts older than the window, then groups remaining alerts
        by correlation score.
        """
        now = time.time()
        # Evict old alerts (keep last `window_seconds` seconds)
        self._buffer = [
            a for a in self._buffer
            if now - a.timestamp <= self.window_seconds
        ]
        if len(self._buffer) < self.min_group_size:
            return []

        # Group by device_id (temporal correlation — same device, close in time)
        groups: list[CorrelationGroup] = []
        used_alert_ids: set[str] = set()

        # First pass: group by device_id
        by_device: dict[str, list[AlertEvent]] = {}
        for alert in self._buffer:
            if alert.alert_id in used_alert_ids:
                continue
            by_device.setdefault(alert.device_id, []).append(alert)

        for device_id, alerts in by_device.items():
            if len(alerts) < self.min_group_size:
                continue
            group = self._build_group(alerts, root_device=device_id)
            for a in alerts:
                used_alert_ids.add(a.alert_id)
            groups.append(group)

        # Second pass: topology-aware correlation (cross-device, same blast radius)
        if self._topology_lookup:
            remaining = [a for a in self._buffer if a.alert_id not in used_alert_ids]
            topo_groups = self._topology_correlate(remaining)
            groups.extend(topo_groups)

        # Third pass: MITRE tactic correlation (same tactic across devices)
        remaining = [a for a in self._buffer if a.alert_id not in used_alert_ids]
        tactic_groups = self._tactic_correlate(remaining)
        groups.extend(tactic_groups)

        # Sort by score (highest first)
        groups.sort(key=lambda g: g.correlation_score, reverse=True)
        return groups

    def _build_group(self, alerts: list[AlertEvent], root_device: str | None = None) -> CorrelationGroup:
        """Build a CorrelationGroup from a list of alerts."""
        group = CorrelationGroup(
            group_id=str(uuid.uuid4())[:8],
            alerts=list(alerts),
            root_device=root_device,
            root_alert_id=alerts[0].alert_id if alerts else None,
        )
        # Compute correlation score
        group.correlation_score = self._compute_score(alerts)
        return group

    def _compute_score(self, alerts: list[AlertEvent]) -> float:
        """Compute a correlation score (0.0 to 1.0) for a group of alerts."""
        if len(alerts) < 2:
            return 0.0

        # Temporal proximity (0 to 1): closer timestamps = higher
        timestamps = [a.timestamp for a in alerts]
        time_spread = max(timestamps) - min(timestamps)
        temporal = max(0.0, 1.0 - (time_spread / self.window_seconds))

        # Attribute match (0 to 1): same device / same MITRE tactic
        devices = {a.device_id for a in alerts}
        tactics = {a.mitre_tactic for a in alerts if a.mitre_tactic}
        attribute = 0.0
        if len(devices) == 1:
            attribute += 0.5  # same device
        if len(tactics) == 1 and tactics:
            attribute += 0.5  # same tactic

        # Topology proximity (0 to 1): if we have topology, check blast radius overlap
        topology = 0.5  # default if no topology available
        if self._topology_lookup and len(devices) > 1:
            try:
                first_blast = self._topology_lookup(list(devices)[0])
                if first_blast:
                    overlap = len(first_blast & devices) / len(devices)
                    topology = overlap
            except Exception:
                pass

        score = (temporal * 0.3) + (topology * 0.4) + (attribute * 0.3)
        return min(1.0, max(0.0, score))

    def _topology_correlate(self, alerts: list[AlertEvent]) -> list[CorrelationGroup]:
        """Group alerts by topology proximity (same blast radius)."""
        if not alerts or not self._topology_lookup:
            return []
        groups: list[CorrelationGroup] = []
        used: set[str] = set()

        for alert in alerts:
            if alert.alert_id in used:
                continue
            try:
                blast = self._topology_lookup(alert.device_id)
            except Exception:
                blast = set()
            if not blast:
                continue
            # Find all other alerts on devices in this blast radius
            members = [alert]
            used.add(alert.alert_id)
            for other in alerts:
                if other.alert_id in used:
                    continue
                if other.device_id in blast or other.device_id == alert.device_id:
                    members.append(other)
                    used.add(other.alert_id)
            if len(members) >= self.min_group_size:
                groups.append(self._build_group(members, root_device=alert.device_id))
        return groups

    def _tactic_correlate(self, alerts: list[AlertEvent]) -> list[CorrelationGroup]:
        """Group alerts by MITRE tactic (same tactic across different devices)."""
        if not alerts:
            return []
        groups: list[CorrelationGroup] = []
        used: set[str] = set()

        by_tactic: dict[str, list[AlertEvent]] = {}
        for alert in alerts:
            if alert.alert_id in used:
                continue
            if alert.mitre_tactic:
                by_tactic.setdefault(alert.mitre_tactic, []).append(alert)

        for tactic, members in by_tactic.items():
            if len(members) >= self.min_group_size:
                for m in members:
                    used.add(m.alert_id)
                groups.append(self._build_group(members))
        return groups

    def status(self) -> dict:
        return {
            "buffered_alerts": len(self._buffer),
            "window_seconds": self.window_seconds,
            "min_group_size": self.min_group_size,
            "has_topology_lookup": self._topology_lookup is not None,
            "fingerprints_tracked": len(self._fingerprints),
        }
