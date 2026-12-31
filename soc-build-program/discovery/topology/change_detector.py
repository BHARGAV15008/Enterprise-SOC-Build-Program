"""discovery.topology.change_detector — Diff two topology snapshots.

Detects:
  - DEVICE_ADD: a new device appeared
  - DEVICE_REMOVE: a device disappeared (after configurable timeout)
  - LINK_ADD: a new link appeared
  - LINK_REMOVE: a link disappeared (outage signal)
  - LINK_STATE_CHANGE: link transitioned up↔down
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class ChangeType(str, Enum):
    DEVICE_ADD = "DEVICE_ADD"
    DEVICE_REMOVE = "DEVICE_REMOVE"
    LINK_ADD = "LINK_ADD"
    LINK_REMOVE = "LINK_REMOVE"
    LINK_STATE_CHANGE = "LINK_STATE_CHANGE"


@dataclass
class TopologyChange:
    change_type: ChangeType
    device_id: str | None = None
    link_signature: str | None = None   # "src->dst:protocol"
    details: dict[str, Any] = None
    severity: str = "low"               # "low" | "medium" | "high" | "critical"
    detected_at: str = ""

    def __post_init__(self) -> None:
        if not self.detected_at:
            self.detected_at = datetime.now(timezone.utc).isoformat()
        if self.details is None:
            self.details = {}
        # Auto-set severity based on change_type
        if self.severity == "low":
            self.severity = self._default_severity()

    def _default_severity(self) -> str:
        return {
            ChangeType.DEVICE_ADD.value: "low",
            ChangeType.DEVICE_REMOVE.value: "medium",
            ChangeType.LINK_ADD.value: "low",
            ChangeType.LINK_REMOVE.value: "high",
            ChangeType.LINK_STATE_CHANGE.value: "high",
        }.get(self.change_type.value if hasattr(self.change_type, "value") else self.change_type, "low")

    def to_dict(self) -> dict:
        return {
            "change_type": self.change_type.value if hasattr(self.change_type, "value") else self.change_type,
            "device_id": self.device_id,
            "link_signature": self.link_signature,
            "details": self.details,
            "severity": self.severity,
            "detected_at": self.detected_at,
        }


class ChangeDetector:
    """Compares two TopologyGraph instances and emits TopologyChange events.

    Usage:
        detector = ChangeDetector()
        changes = detector.diff(previous_graph, current_graph)
        for change in changes:
            if change.change_type == ChangeType.LINK_REMOVE:
                alert_team(change)
    """

    def diff(self, previous: "TopologyGraph | None", current: "TopologyGraph") -> list[TopologyChange]:
        """Compute changes between two graph snapshots.

        If previous is None (first run), all current devices and links are ADD.
        """
        from .graph import TopologyGraph
        changes: list[TopologyChange] = []

        if previous is None:
            # First run — emit ADD for everything
            for node_id, data in current._graph.nodes(data=True):
                changes.append(TopologyChange(
                    change_type=ChangeType.DEVICE_ADD,
                    device_id=node_id,
                    details={"device": {k: v for k, v in data.items() if k != "id"}},
                ))
            for u, v, k, data in current._graph.edges(keys=True, data=True):
                sig = self._link_signature(u, v, data)
                changes.append(TopologyChange(
                    change_type=ChangeType.LINK_ADD,
                    link_signature=sig,
                    details={"src": u, "dst": v, "protocol": data.get("protocol")},
                ))
            return changes

        # Compare devices
        prev_nodes = set(previous._graph.nodes())
        curr_nodes = set(current._graph.nodes())

        # New devices
        for node_id in curr_nodes - prev_nodes:
            data = current._graph.nodes[node_id]
            changes.append(TopologyChange(
                change_type=ChangeType.DEVICE_ADD,
                device_id=node_id,
                details={"device": {k: v for k, v in data.items() if k != "id"}},
            ))
        # Removed devices
        for node_id in prev_nodes - curr_nodes:
            data = previous._graph.nodes[node_id]
            changes.append(TopologyChange(
                change_type=ChangeType.DEVICE_REMOVE,
                device_id=node_id,
                details={"device": {k: v for k, v in data.items() if k != "id"}},
            ))

        # Compare links (by signature)
        prev_links = self._links_by_signature(previous)
        curr_links = self._links_by_signature(current)
        prev_sigs = set(prev_links.keys())
        curr_sigs = set(curr_links.keys())

        # New links
        for sig in curr_sigs - prev_sigs:
            edge_data = curr_links[sig]
            changes.append(TopologyChange(
                change_type=ChangeType.LINK_ADD,
                link_signature=sig,
                details={"src": edge_data["src"], "dst": edge_data["dst"],
                         "protocol": edge_data["protocol"]},
            ))
        # Removed links
        for sig in prev_sigs - curr_sigs:
            edge_data = prev_links[sig]
            changes.append(TopologyChange(
                change_type=ChangeType.LINK_REMOVE,
                link_signature=sig,
                details={"src": edge_data["src"], "dst": edge_data["dst"],
                         "protocol": edge_data["protocol"]},
            ))
        # State changes (links present in both but state changed)
        for sig in prev_sigs & curr_sigs:
            prev_state = prev_links[sig]["state"]
            curr_state = curr_links[sig]["state"]
            if prev_state != curr_state:
                changes.append(TopologyChange(
                    change_type=ChangeType.LINK_STATE_CHANGE,
                    link_signature=sig,
                    details={"src": curr_links[sig]["src"], "dst": curr_links[sig]["dst"],
                             "previous_state": prev_state, "current_state": curr_state},
                ))

        return changes

    def _links_by_signature(self, graph: "TopologyGraph") -> dict[str, dict]:
        """Index all links by their canonical signature for diff."""
        result: dict[str, dict] = {}
        for u, v, k, data in graph._graph.edges(keys=True, data=True):
            sig = self._link_signature(u, v, data)
            result[sig] = {
                "src": u, "dst": v,
                "src_port": data.get("src_port"),
                "dst_port": data.get("dst_port"),
                "protocol": data.get("protocol"),
                "link_type": data.get("link_type"),
                "state": data.get("state"),
            }
        return result

    def _link_signature(self, src: str, dst: str, data: dict) -> str:
        """Canonical link signature for diff comparison."""
        # Sort src/dst so A→B and B→A are the same link
        endpoints = sorted([src, dst])
        return f"{endpoints[0]}->{endpoints[1]}:{data.get('protocol', 'LLDP')}:{data.get('src_port', '')}:{data.get('dst_port', '')}"
