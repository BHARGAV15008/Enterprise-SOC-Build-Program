"""tests.unit.test_stp_monitor — STP root bridge monitoring tests."""
from __future__ import annotations

import pytest

from discovery.stp.monitor import STPMonitor, STPBridge, STPRootChange, STPPortState


@pytest.fixture
def monitor():
    return STPMonitor(expected_root="32768:00:1b:44:11:3a:b7")


class TestSTPMonitor:
    def test_update_bridge_state(self, monitor):
        bridge = monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
            root_port=24,
            root_path_cost=19,
            port_states={1: 5, 2: 5, 24: 5},
        )
        assert isinstance(bridge, STPBridge)
        assert bridge.device_id == "sw1"
        assert bridge.is_root is False
        assert bridge.port_states[1] == STPPortState.FORWARDING

    def test_root_bridge_detection(self, monitor):
        """A bridge whose bridge_id == root_bridge_id is the root."""
        monitor.update_bridge_state(
            device_id="sw0",
            bridge_id="32768:00:1b:44:11:3a:b7",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
            port_states={1: 5},
        )
        bridge = monitor.get_bridge("sw0")
        assert bridge.is_root is True

    def test_root_bridge_change_detected(self, monitor):
        """Changing the root bridge should trigger a STPRootChange."""
        # First update: root is b7
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
        )
        # Second update: root changed to b9 (unexpected!)
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b9",
        )
        changes = monitor.get_root_changes()
        assert len(changes) == 1
        assert changes[0].old_root == "32768:00:1b:44:11:3a:b7"
        assert changes[0].new_root == "32768:00:1b:44:11:3a:b9"
        assert changes[0].severity == "critical"

    def test_no_change_when_root_stable(self, monitor):
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
        )
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b7",  # same root
        )
        changes = monitor.get_root_changes()
        assert len(changes) == 0

    def test_get_current_root(self, monitor):
        monitor.update_bridge_state(
            device_id="sw0",
            bridge_id="32768:00:1b:44:11:3a:b7",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
        )
        assert monitor.get_current_root() == "32768:00:1b:44:11:3a:b7"

    def test_get_root_bridges(self, monitor):
        monitor.update_bridge_state(
            device_id="sw0",
            bridge_id="root-id",
            root_bridge_id="root-id",
        )
        roots = monitor.get_root_bridges()
        assert len(roots) == 1
        assert roots[0].device_id == "sw0"

    def test_multiple_roots_detected(self, monitor):
        """Multiple bridges claiming to be root = network partition."""
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="root-a",
            root_bridge_id="root-a",
        )
        monitor.update_bridge_state(
            device_id="sw2",
            bridge_id="root-b",
            root_bridge_id="root-b",
        )
        multiple = monitor.check_for_multiple_roots()
        assert len(multiple) == 2

    def test_blocked_ports(self, monitor):
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
            port_states={1: 5, 2: 2, 3: 5, 4: 2},  # ports 2+4 are blocking
        )
        blocked = monitor.get_blocked_ports()
        assert len(blocked) == 2
        assert ("sw1", 2) in blocked

    def test_forwarding_ports(self, monitor):
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
            port_states={1: 5, 2: 2, 3: 5},
        )
        forwarding = monitor.get_forwarding_ports()
        assert len(forwarding) == 2
        assert ("sw1", 1) in forwarding

    def test_check_expected_root_match(self, monitor):
        monitor.update_bridge_state(
            device_id="sw0",
            bridge_id="32768:00:1b:44:11:3a:b7",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
        )
        assert monitor.check_expected_root() is True

    def test_check_expected_root_mismatch(self, monitor):
        monitor.update_bridge_state(
            device_id="sw0",
            bridge_id="32768:00:1b:44:11:3a:b9",
            root_bridge_id="32768:00:1b:44:11:3a:b9",
        )
        assert monitor.check_expected_root() is False

    def test_root_changes_filtered_by_since(self, monitor):
        import time
        old_ts = time.time() - 3600
        monitor._root_changes.append(STPRootChange(
            device_id="sw1", old_root="a", new_root="b", detected_at=old_ts,
        ))
        recent_changes = monitor.get_root_changes(since=time.time() - 1800)
        assert len(recent_changes) == 0

    def test_clear_changes(self, monitor):
        monitor._root_changes.append(STPRootChange(device_id="sw1", old_root="a", new_root="b"))
        count = monitor.clear_changes()
        assert count == 1
        assert len(monitor.get_root_changes()) == 0

    def test_status(self, monitor):
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
            port_states={1: 5, 2: 2},
        )
        status = monitor.status()
        assert status["bridges_monitored"] == 1
        assert "current_root" in status
        assert "blocked_ports" in status

    def test_bridge_to_dict(self, monitor):
        monitor.update_bridge_state(
            device_id="sw1",
            bridge_id="32768:00:1b:44:11:3a:b8",
            root_bridge_id="32768:00:1b:44:11:3a:b7",
            port_states={1: 5},
        )
        bridge = monitor.get_bridge("sw1")
        d = bridge.to_dict()
        assert d["device_id"] == "sw1"
        assert d["port_states"]["1"] == "forwarding"
