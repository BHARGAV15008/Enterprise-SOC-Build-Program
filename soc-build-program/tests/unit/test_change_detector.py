"""tests.unit.test_change_detector — Topology change detection tests."""
from __future__ import annotations

import pytest

from discovery.topology.graph import TopologyGraph, DeviceNode, TopologyLink
from discovery.topology.change_detector import ChangeDetector, ChangeType, TopologyChange


@pytest.fixture
def detector() -> ChangeDetector:
    return ChangeDetector()


@pytest.fixture
def base_graph() -> TopologyGraph:
    g = TopologyGraph()
    g.add_device(DeviceNode(id="dev1", hostname="a", ip_address="10.0.0.1", device_type="router"))
    g.add_device(DeviceNode(id="dev2", hostname="b", ip_address="10.0.0.2", device_type="switch"))
    g.add_link(TopologyLink(src_device_id="dev1", dst_device_id="dev2", protocol="LLDP"))
    return g


def test_first_run_emits_all_adds(detector, base_graph):
    """First run (previous=None) should emit DEVICE_ADD + LINK_ADD for everything."""
    changes = detector.diff(None, base_graph)
    add_count = sum(1 for c in changes if c.change_type == ChangeType.DEVICE_ADD)
    link_add_count = sum(1 for c in changes if c.change_type == ChangeType.LINK_ADD)
    assert add_count == 2
    assert link_add_count == 1


def test_no_changes_returns_empty(detector, base_graph):
    """Identical graphs should produce zero changes."""
    changes = detector.diff(base_graph, base_graph)
    assert changes == []


def test_device_add_detected(detector, base_graph):
    """A new device should trigger DEVICE_ADD."""
    new_graph = TopologyGraph()
    new_graph.add_device(DeviceNode(id="dev1", hostname="a", ip_address="10.0.0.1", device_type="router"))
    new_graph.add_device(DeviceNode(id="dev2", hostname="b", ip_address="10.0.0.2", device_type="switch"))
    new_graph.add_device(DeviceNode(id="dev3", hostname="c", ip_address="10.0.0.3", device_type="server"))
    new_graph.add_link(TopologyLink(src_device_id="dev1", dst_device_id="dev2", protocol="LLDP"))

    changes = detector.diff(base_graph, new_graph)
    adds = [c for c in changes if c.change_type == ChangeType.DEVICE_ADD]
    assert len(adds) == 1
    assert adds[0].device_id == "dev3"


def test_device_remove_detected(detector, base_graph):
    """A missing device should trigger DEVICE_REMOVE."""
    new_graph = TopologyGraph()
    new_graph.add_device(DeviceNode(id="dev1", hostname="a", ip_address="10.0.0.1", device_type="router"))
    # dev2 missing — but link still implicitly removed (since dev2 is gone, the edge is too)

    changes = detector.diff(base_graph, new_graph)
    removes = [c for c in changes if c.change_type == ChangeType.DEVICE_REMOVE]
    assert len(removes) == 1
    assert removes[0].device_id == "dev2"


def test_link_add_detected(detector, base_graph):
    """A new link should trigger LINK_ADD."""
    new_graph = TopologyGraph()
    new_graph.add_device(DeviceNode(id="dev1", hostname="a", ip_address="10.0.0.1", device_type="router"))
    new_graph.add_device(DeviceNode(id="dev2", hostname="b", ip_address="10.0.0.2", device_type="switch"))
    new_graph.add_link(TopologyLink(src_device_id="dev1", dst_device_id="dev2", protocol="LLDP"))
    new_graph.add_link(TopologyLink(src_device_id="dev1", dst_device_id="dev2", protocol="BGP"))

    changes = detector.diff(base_graph, new_graph)
    adds = [c for c in changes if c.change_type == ChangeType.LINK_ADD]
    assert len(adds) == 1
    assert "BGP" in adds[0].link_signature


def test_link_remove_detected(detector, base_graph):
    """A missing link should trigger LINK_REMOVE."""
    new_graph = TopologyGraph()
    new_graph.add_device(DeviceNode(id="dev1", hostname="a", ip_address="10.0.0.1", device_type="router"))
    new_graph.add_device(DeviceNode(id="dev2", hostname="b", ip_address="10.0.0.2", device_type="switch"))
    # No links

    changes = detector.diff(base_graph, new_graph)
    removes = [c for c in changes if c.change_type == ChangeType.LINK_REMOVE]
    assert len(removes) == 1


def test_link_state_change_detected(detector, base_graph):
    """A state change on an existing link should trigger LINK_STATE_CHANGE."""
    new_graph = TopologyGraph()
    new_graph.add_device(DeviceNode(id="dev1", hostname="a", ip_address="10.0.0.1", device_type="router"))
    new_graph.add_device(DeviceNode(id="dev2", hostname="b", ip_address="10.0.0.2", device_type="switch"))
    new_graph.add_link(TopologyLink(src_device_id="dev1", dst_device_id="dev2", protocol="LLDP", state="down"))

    changes = detector.diff(base_graph, new_graph)
    state_changes = [c for c in changes if c.change_type == ChangeType.LINK_STATE_CHANGE]
    assert len(state_changes) == 1
    assert state_changes[0].details["previous_state"] == "up"
    assert state_changes[0].details["current_state"] == "down"


def test_change_severity_default():
    """Each change type should have a default severity."""
    assert TopologyChange(change_type=ChangeType.DEVICE_ADD).severity == "low"
    assert TopologyChange(change_type=ChangeType.DEVICE_REMOVE).severity == "medium"
    assert TopologyChange(change_type=ChangeType.LINK_ADD).severity == "low"
    assert TopologyChange(change_type=ChangeType.LINK_REMOVE).severity == "high"
    assert TopologyChange(change_type=ChangeType.LINK_STATE_CHANGE).severity == "high"


def test_change_to_dict():
    """TopologyChange should serialize to a dict cleanly."""
    change = TopologyChange(
        change_type=ChangeType.LINK_REMOVE,
        link_signature="dev1->dev2:LLDP:",
        details={"src": "dev1", "dst": "dev2", "protocol": "LLDP"},
    )
    d = change.to_dict()
    assert d["change_type"] == "LINK_REMOVE"
    assert d["link_signature"] == "dev1->dev2:LLDP:"
    assert d["severity"] == "high"
    assert d["details"]["src"] == "dev1"


def test_change_detector_with_empty_previous(detector):
    """An empty previous graph should treat everything as ADD."""
    current = TopologyGraph()
    current.add_device(DeviceNode(id="a", hostname="a", ip_address="10.0.0.1", device_type="router"))
    current.add_device(DeviceNode(id="b", hostname="b", ip_address="10.0.0.2", device_type="switch"))
    current.add_link(TopologyLink(src_device_id="a", dst_device_id="b", protocol="LLDP"))

    changes = detector.diff(None, current)
    assert len(changes) == 3  # 2 DEVICE_ADD + 1 LINK_ADD
    assert all(c.change_type in [ChangeType.DEVICE_ADD, ChangeType.LINK_ADD] for c in changes)
