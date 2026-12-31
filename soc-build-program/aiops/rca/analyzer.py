"""aiops.rca.analyzer — Root cause analysis via topology graph traversal.

When a Critical alert or correlation group fires, the analyzer:
  1. Identifies the affected device
  2. Traverses the topology graph upstream (toward core)
  3. Checks each upstream device for anomalies + recent alerts
  4. Scores each candidate root cause
  5. Returns the top candidates + blast radius
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

from ..correlation.engine import AlertEvent, CorrelationGroup


@dataclass
class RootCauseCandidate:
    """A candidate root cause device."""
    device_id: str
    hostname: str = ""
    score: float = 0.0                  # 0.0 to 1.0
    anomaly_score: float = 0.0          # from the anomaly detector
    topology_distance: int = 0         # hops from the affected device
    temporal_proximity: float = 0.0     # 0-1, how close in time
    recent_alerts: list[dict] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)  # metric_name → current value
    is_root_cause: bool = False         # True if this is the #1 candidate

    def to_dict(self) -> dict:
        return {
            "device_id": self.device_id,
            "hostname": self.hostname,
            "score": round(self.score, 4),
            "anomaly_score": round(self.anomaly_score, 4),
            "topology_distance": self.topology_distance,
            "temporal_proximity": round(self.temporal_proximity, 4),
            "recent_alerts_count": len(self.recent_alerts),
            "metrics": self.metrics,
            "is_root_cause": self.is_root_cause,
        }


@dataclass
class RCAResult:
    """Complete root cause analysis result."""
    incident_id: str
    affected_device_id: str
    affected_device_hostname: str = ""
    symptom: str = ""                   # e.g., "slow response", "unreachable"
    root_cause: RootCauseCandidate | None = None
    candidates: list[RootCauseCandidate] = field(default_factory=list)
    blast_radius: list[str] = field(default_factory=list)  # device_ids affected
    correlated_alerts: list[dict] = field(default_factory=list)
    correlation_group_id: str | None = None
    confidence: float = 0.0             # 0.0 to 1.0
    created_at: float = field(default_factory=time.time)
    explanation: str = ""               # NL explanation (filled by NLExplainer)
    recommended_action: str = ""

    def to_dict(self) -> dict:
        return {
            "incident_id": self.incident_id,
            "affected_device_id": self.affected_device_id,
            "affected_device_hostname": self.affected_device_hostname,
            "symptom": self.symptom,
            "root_cause": self.root_cause.to_dict() if self.root_cause else None,
            "candidates": [c.to_dict() for c in self.candidates],
            "blast_radius": self.blast_radius,
            "correlated_alerts": self.correlated_alerts,
            "correlation_group_id": self.correlation_group_id,
            "confidence": round(self.confidence, 4),
            "created_at": self.created_at,
            "explanation": self.explanation,
            "recommended_action": self.recommended_action,
        }


class RootCauseAnalyzer:
    """Analyzes alerts to find the root cause via topology traversal.

    Usage:
        analyzer = RootCauseAnalyzer(
            topology_graph=phase2_graph,
            anomaly_lookup=lambda device_id: anomaly_score,
            alert_lookup=lambda device_id: recent_alerts,
        )
        result = analyzer.analyze(
            affected_device_id="server1",
            symptom="slow response",
            correlation_group=group,
        )
        print(result.explanation)  # NL explanation
    """

    def __init__(
        self,
        topology_graph: Any | None = None,       # Phase 2 TopologyGraph
        anomaly_lookup: Any | None = None,        # callable(device_id) → float (0-1)
        alert_lookup: Any | None = None,            # callable(device_id) → list[dict]
        metric_lookup: Any | None = None,          # callable(device_id) → dict[metric, value]
        max_hops: int = 5,                          # max BFS depth
    ):
        self._topology = topology_graph
        self._anomaly_lookup = anomaly_lookup
        self._alert_lookup = alert_lookup
        self._metric_lookup = metric_lookup
        self._max_hops = max_hops

    def analyze(
        self,
        affected_device_id: str,
        symptom: str = "alert",
        correlation_group: CorrelationGroup | None = None,
        affected_hostname: str = "",
    ) -> RCAResult:
        """Perform root cause analysis for an affected device.

        Returns an RCAResult with the top root cause candidates + blast radius.
        """
        incident_id = f"rca-{uuid.uuid4().hex[:8]}"
        result = RCAResult(
            incident_id=incident_id,
            affected_device_id=affected_device_id,
            affected_device_hostname=affected_hostname,
            symptom=symptom,
            correlation_group_id=correlation_group.group_id if correlation_group else None,
            correlated_alerts=[a.to_dict() for a in correlation_group.alerts] if correlation_group else [],
        )

        # Compute blast radius from the topology graph
        if self._topology and affected_device_id in self._topology._graph:
            blast = self._topology.blast_radius(affected_device_id)
            result.blast_radius = [d.id for d in blast]
        else:
            result.blast_radius = []

        # Traverse upstream to find candidates
        candidates = self._find_candidates(affected_device_id)
        result.candidates = candidates

        # Select the best candidate as root cause
        if candidates:
            result.root_cause = candidates[0]
            result.root_cause.is_root_cause = True
            result.confidence = candidates[0].score
            result.recommended_action = self._recommend_action(result.root_cause)
        else:
            result.confidence = 0.0
            result.recommended_action = "Investigate manually — no root cause candidates found."

        return result

    def _find_candidates(self, affected_device_id: str) -> list[RootCauseCandidate]:
        """BFS traversal from the affected device to find root cause candidates."""
        if not self._topology:
            return []
        candidates: list[RootCauseCandidate] = []

        # Get all neighbors within max_hops
        try:
            visited: set[str] = {affected_device_id}
            queue: list[tuple[str, int]] = [(affected_device_id, 0)]
            while queue:
                device_id, hops = queue.pop(0)
                if hops > self._max_hops:
                    continue
                # Get neighbors
                neighbors = self._topology.get_neighbors(device_id)
                for neighbor in neighbors:
                    if neighbor.id in visited:
                        continue
                    visited.add(neighbor.id)
                    queue.append((neighbor.id, hops + 1))

                    # Check this neighbor as a candidate
                    candidate = RootCauseCandidate(
                        device_id=neighbor.id,
                        hostname=neighbor.hostname,
                        topology_distance=hops + 1,
                    )
                    # Anomaly score
                    if self._anomaly_lookup:
                        try:
                            candidate.anomaly_score = float(self._anomaly_lookup(neighbor.id))
                        except Exception:
                            candidate.anomaly_score = 0.0
                    # Recent alerts
                    if self._alert_lookup:
                        try:
                            candidate.recent_alerts = self._alert_lookup(neighbor.id) or []
                        except Exception:
                            candidate.recent_alerts = []
                    # Metrics
                    if self._metric_lookup:
                        try:
                            candidate.metrics = self._metric_lookup(neighbor.id) or {}
                        except Exception:
                            candidate.metrics = {}
                    # Temporal proximity (simplified: 1.0 if within 5 min, else 0.5)
                    candidate.temporal_proximity = 1.0 if candidate.recent_alerts else 0.5
                    # Compute overall score
                    candidate.score = self._compute_score(candidate)
                    candidates.append(candidate)
        except Exception:
            pass

        # Sort by score (highest first)
        candidates.sort(key=lambda c: c.score, reverse=True)
        return candidates

    def _compute_score(self, candidate: RootCauseCandidate) -> float:
        """Compute a root cause score (0.0 to 1.0) for a candidate.

        Formula:
          score = (anomaly_score * 0.4) +
                  (topology_proximity * 0.3) +
                  (temporal_proximity * 0.2) +
                  (alert_count_factor * 0.1)
        """
        # Topology proximity: closer = higher (1/dist, clamped)
        topology_proximity = max(0.0, 1.0 / max(candidate.topology_distance, 1))
        # Alert count factor: more recent alerts = higher (log scale)
        alert_count = len(candidate.recent_alerts)
        alert_factor = min(1.0, alert_count / 5.0)  # cap at 5 alerts = 1.0

        score = (
            candidate.anomaly_score * 0.4 +
            topology_proximity * 0.3 +
            candidate.temporal_proximity * 0.2 +
            alert_factor * 0.1
        )
        return min(1.0, max(0.0, score))

    def _recommend_action(self, root_cause: RootCauseCandidate) -> str:
        """Generate a recommended action based on the root cause type."""
        if root_cause.anomaly_score > 0.8:
            return f"Isolate {root_cause.hostname or root_cause.device_id} — critical anomaly detected (score={root_cause.anomaly_score:.2f}). Engage IR team."
        elif root_cause.anomaly_score > 0.5:
            return f"Investigate {root_cause.hostname or root_cause.device_id} — moderate anomaly (score={root_cause.anomaly_score:.2f}). Check recent config changes."
        elif len(root_cause.recent_alerts) > 3:
            return f"Check {root_cause.hostname or root_cause.device_id} — {len(root_cause.recent_alerts)} recent alerts suggest active issue."
        else:
            return f"Monitor {root_cause.hostname or root_cause.device_id} — possible contributing factor but not definitive root cause."

    def status(self) -> dict:
        return {
            "has_topology": self._topology is not None,
            "has_anomaly_lookup": self._anomaly_lookup is not None,
            "has_alert_lookup": self._alert_lookup is not None,
            "has_metric_lookup": self._metric_lookup is not None,
            "max_hops": self._max_hops,
        }
