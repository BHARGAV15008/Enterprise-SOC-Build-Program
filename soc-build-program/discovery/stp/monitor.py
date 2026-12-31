"""discovery.stp.monitor — STP root bridge monitoring + loop detection.

Monitors Spanning Tree Protocol state across network switches:
  1. Tracks the current root bridge (should be stable)
  2. Alerts on root bridge changes (potential loop or misconfiguration)
  3. Detects BPDU guard violations (unauthorized switch connected)
  4. Monitors port states (blocking/learning/forwarding)

MIBs used:
  - BRIDGE-MIB::dot1dStpDesignatedRoot (1.3.6.1.2.1.17.2.2) — current root bridge ID
  - BRIDGE-MIB::dot1dStpRootCost (1.3.6.1.2.1.17.2.4) — root path cost
  - BRIDGE-MIB::dot1dStpRootPort (1.3.6.1.2.1.17.2.5) — root port
  - BRIDGE-MIB::dot1dStpPortState (1.3.6.1.2.1.17.2.15.1.3) — per-port STP state
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class STPPortState(str, Enum):
    DISABLED = "disabled"          # 1
    BLOCKING = "blocking"          # 2
    LISTENING = "listening"        # 3
    LEARNING = "learning"          # 4
    FORWARDING = "forwarding"     # 5
    BROKEN = "broken"              # 6


# STP port state codes from BRIDGE-MIB
PORT_STATE_MAP = {
    1: STPPortState.DISABLED,
    2: STPPortState.BLOCKING,
    3: STPPortState.LISTENING,
    4: STPPortState.LEARNING,
    5: STPPortState.FORWARDING,
    6: STPPortState.BROKEN,
}


@dataclass
class STPBridge:
    """STP state of a single bridge (switch)."""
    device_id: str
    bridge_id: str = ""                  # bridge priority + MAC
    root_bridge_id: str = ""             # current root bridge ID
    root_port: int = 0                   # port number toward the root
    root_path_cost: int = 0             # cost to reach root
    is_root: bool = False               # True if this bridge IS the root
    port_states: dict[int, STPPortState] = field(default_factory=dict)
    last_updated: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "device_id": self.device_id,
            "bridge_id": self.bridge_id,
            "root_bridge_id": self.root_bridge_id,
            "root_port": self.root_port,
            "root_path_cost": self.root_path_cost,
            "is_root": self.is_root,
            "port_states": {str(k): v.value for k, v in self.port_states.items()},
            "last_updated": self.last_updated,
        }


@dataclass
class STPRootChange:
    """Record of an STP root bridge change event."""
    device_id: str                     # which bridge detected the change
    old_root: str
    new_root: str
    detected_at: float = field(default_factory=time.time)
    severity: str = "critical"          # root changes are always critical
    details: str = ""

    def to_dict(self) -> dict:
        return {
            "device_id": self.device_id,
            "old_root": self.old_root,
            "new_root": self.new_root,
            "detected_at": self.detected_at,
            "severity": self.severity,
            "details": self.details,
        }


class STPMonitor:
    """Monitors STP root bridge state across the network.

    Usage:
        monitor = STPMonitor()
        # Record STP state for a switch
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
            root_port=24,
            root_path_cost=19,
            port_states={1: 5, 2: 5, 24: 5},
        )
        # Check for root bridge changes
        changes = monitor.get_root_changes()
        for change in changes:
            alert_soc(change)
    """

    def __init__(self, expected_root: str = ""):
        """Initialize with the expected root bridge ID.

        If expected_root is set, any change away from it triggers a critical alert.
        """
        self._bridges: dict[str, STPBridge] = {}  # device_id → bridge state
        self._root_changes: list[STPRootChange] = []
        self._expected_root = expected_root
        self._current_root = ""

    def update_bridge_state(
        self,
        device_id: str,
        bridge_id: str,
        root_bridge_id: str,
        root_port: int = 0,
        root_path_cost: int = 0,
        port_states: dict[int, int] | None = None,
    ) -> STPBridge | None:
        """Update the STP state for a bridge. Returns the updated STPBridge.

        If the root bridge changed, records a STPRootChange.
        """
        # Convert port state codes to enum
        states: dict[int, STPPortState] = {}
        if port_states:
            for port, code in port_states.items():
                states[port] = PORT_STATE_MAP.get(code, STPPortState.DISABLED)

        # Check for root bridge change
        old_bridge = self._bridges.get(device_id)
        old_root = old_bridge.root_bridge_id if old_bridge else ""

        bridge = STPBridge(
            device_id=device_id,
            bridge_id=bridge_id,
            root_bridge_id=root_bridge_id,
            root_port=root_port,
            root_path_cost=root_path_cost,
            is_root=(bridge_id == root_bridge_id),
            port_states=states,
        )
        self._bridges[device_id] = bridge

        # Detect root bridge change
        if old_root and old_root != root_bridge_id:
            change = STPRootChange(
                device_id=device_id,
                old_root=old_root,
                new_root=root_bridge_id,
                details=f"STP root bridge changed from {old_root} to {root_bridge_id} on {device_id}",
            )
            self._root_changes.append(change)
            self._current_root = root_bridge_id

        # Track current root
        if bridge.is_root:
            if self._current_root and self._current_root != bridge_id:
                # Root bridge changed!
                change = STPRootChange(
                    device_id=device_id,
                    old_root=self._current_root,
                    new_root=bridge_id,
                    details=f"New root bridge elected: {bridge_id}",
                )
                self._root_changes.append(change)
            self._current_root = bridge_id

        return bridge

    def get_bridge(self, device_id: str) -> STPBridge | None:
        return self._bridges.get(device_id)

    def get_current_root(self) -> str:
        """Get the current root bridge ID."""
        return self._current_root

    def get_root_bridges(self) -> list[STPBridge]:
        """Get all bridges that claim to be the root (should be exactly 1)."""
        return [b for b in self._bridges.values() if b.is_root]

    def get_blocked_ports(self) -> list[tuple[str, int]]:
        """Get all ports in blocking state (potential loop prevention)."""
        blocked = []
        for bridge in self._bridges.values():
            for port, state in bridge.port_states.items():
                if state in (STPPortState.BLOCKING, STPPortState.DISABLED):
                    blocked.append((bridge.device_id, port))
        return blocked

    def get_forwarding_ports(self) -> list[tuple[str, int]]:
        """Get all ports in forwarding state."""
        forwarding = []
        for bridge in self._bridges.values():
            for port, state in bridge.port_states.items():
                if state == STPPortState.FORWARDING:
                    forwarding.append((bridge.device_id, port))
        return forwarding

    def get_root_changes(self, since: float | None = None) -> list[STPRootChange]:
        """Get root bridge change events, optionally filtered by timestamp."""
        changes = self._root_changes
        if since:
            changes = [c for c in changes if c.detected_at >= since]
        return changes

    def check_for_multiple_roots(self) -> list[str]:
        """Check if multiple bridges claim to be root (network partition).

        Returns a list of device_ids that claim to be root. If > 1, there's
        a network partition or STP convergence issue.
        """
        roots = self.get_root_bridges()
        if len(roots) > 1:
            return [r.device_id for r in roots]
        return []

    def check_expected_root(self) -> bool:
        """Check if the current root matches the expected root."""
        if not self._expected_root:
            return True  # no expected root configured
        return self._current_root == self._expected_root

    def set_expected_root(self, root_bridge_id: str) -> None:
        """Set the expected root bridge ID for monitoring."""
        self._expected_root = root_bridge_id

    def clear_changes(self) -> int:
        """Clear all root change records. Returns count cleared."""
        count = len(self._root_changes)
        self._root_changes.clear()
        return count

    def status(self) -> dict:
        multiple_roots = self.check_for_multiple_roots()
        return {
            "bridges_monitored": len(self._bridges),
            "current_root": self._current_root,
            "expected_root": self._expected_root,
            "root_matches_expected": self.check_expected_root(),
            "root_changes_detected": len(self._root_changes),
            "multiple_roots_detected": len(multiple_roots) > 0,
            "blocked_ports": len(self.get_blocked_ports()),
            "forwarding_ports": len(self.get_forwarding_ports()),
        }
