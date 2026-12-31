"""tests.unit.test_topology_worker — Topology worker tests (mock mode).

Tests the discovery cycle end-to-end using mock data (no real SNMP devices needed).
"""
from __future__ import annotations

import asyncio

import pytest
import pytest_asyncio

from discovery.workers.topology_worker import TopologyWorker
from discovery.topology.graph import TopologyGraph, DeviceNode, TopologyLink
from discovery.topology.change_detector import ChangeDetector, ChangeType


@pytest_asyncio.fixture
async def mock_worker():
    """A topology worker in MOCK mode (no real network devices needed)."""
    worker = TopologyWorker(
        storage_dsn="postgresql://soc:soc@nonexistent.invalid:5432/soc",  # won't connect
        subnets=["10.20.10.0/24"],
        site_id="test-site",
        mock_mode=True,
        poll_interval_s=999,
    )
    # Skip storage start (we're not connecting to a real DB)
    worker._previous_graph = None
    return worker


@pytest.mark.asyncio
async def test_mock_discover_devices(mock_worker):
    """Mock discovery should return 7 synthetic devices."""
    devices = mock_worker._mock_discover_devices()
    assert len(devices) == 7
    types = {d.device_type for d in devices}
    assert "router" in types
    assert "switch" in types
    assert "firewall" in types
    assert "server" in types


@pytest.mark.asyncio
async def test_mock_build_graph_creates_devices(mock_worker):
    """Mock graph build should create 7 device nodes."""
    devices = mock_worker._mock_discover_devices()
    graph = mock_worker._mock_build_graph(devices)
    assert graph.device_count() == 7


@pytest.mark.asyncio
async def test_mock_build_graph_creates_links(mock_worker):
    """Mock graph build should create topology links (LLDP + BGP)."""
    devices = mock_worker._mock_discover_devices()
    graph = mock_worker._mock_build_graph(devices)
    assert graph.link_count() >= 7  # 7 mock links defined
    # Verify there's at least one BGP link
    has_bgp = any(
        data.get("protocol") == "BGP"
        for u, v, k, data in graph._graph.edges(keys=True, data=True)
    )
    assert has_bgp


@pytest.mark.asyncio
async def test_mock_graph_has_cytoscape_export(mock_worker):
    """The mock graph should export to Cytoscape JSON cleanly."""
    devices = mock_worker._mock_discover_devices()
    graph = mock_worker._mock_build_graph(devices)
    cyto = graph.to_cytoscape()
    assert "elements" in cyto
    assert len(cyto["elements"]["nodes"]) == 7
    assert len(cyto["elements"]["edges"]) >= 7


@pytest.mark.asyncio
async def test_mock_graph_shortest_path(mock_worker):
    """Find a path between two mock devices."""
    devices = mock_worker._mock_discover_devices()
    graph = mock_worker._mock_build_graph(devices)
    # Path from app-server-01 to db-server-01
    src = "dev-005056a12b3c"  # app-server-01
    dst = "dev-005056a12b4e"  # db-server-01
    path = graph.shortest_path(src, dst)
    assert path is not None
    assert path[0] == src
    assert path[-1] == dst


@pytest.mark.asyncio
async def test_mock_graph_blast_radius(mock_worker):
    """Compute blast radius for a switch failure."""
    devices = mock_worker._mock_discover_devices()
    graph = mock_worker._mock_build_graph(devices)
    # If core-switch-01 fails, app-server-01 should be affected
    blast = graph.blast_radius("dev-001b44113ab8")  # core-switch-01
    affected_ids = {d.id for d in blast}
    assert "dev-005056a12b3c" in affected_ids  # app-server-01


@pytest.mark.asyncio
async def test_change_detection_on_first_run(mock_worker):
    """First run (no previous graph) should emit all DEVICE_ADD + LINK_ADD."""
    devices = mock_worker._mock_discover_devices()
    graph = mock_worker._mock_build_graph(devices)
    detector = ChangeDetector()
    changes = detector.diff(None, graph)
    add_count = sum(1 for c in changes if c.change_type == ChangeType.DEVICE_ADD)
    link_add_count = sum(1 for c in changes if c.change_type == ChangeType.LINK_ADD)
    assert add_count == 7
    assert link_add_count == 7


@pytest.mark.asyncio
async def test_change_detection_on_steady_state(mock_worker):
    """Identical previous + current graphs should produce zero changes."""
    devices = mock_worker._mock_discover_devices()
    graph = mock_worker._mock_build_graph(devices)
    detector = ChangeDetector()
    changes = detector.diff(graph, graph)
    assert changes == []


@pytest.mark.asyncio
async def test_change_detection_on_device_addition(mock_worker):
    """Adding a device should emit a DEVICE_ADD change."""
    devices = mock_worker._mock_discover_devices()
    graph = mock_worker._mock_build_graph(devices)

    # Create a new graph with an extra device
    graph2 = TopologyGraph()
    for node_id, data in graph._graph.nodes(data=True):
        graph2.add_device(DeviceNode(**{k: v for k, v in data.items() if k in DeviceNode.__dataclass_fields__}))
    # Add a new device
    graph2.add_device(DeviceNode(
        id="dev-new-server", hostname="new-server", ip_address="10.20.10.99",
        device_type="server", vendor="vmware", site_id="test-site",
    ))
    for u, v, k, data in graph._graph.edges(keys=True, data=True):
        graph2.add_link(TopologyLink(**{k_: v_ for k_, v_ in data.items() if k_ in TopologyLink.__dataclass_fields__}))

    detector = ChangeDetector()
    changes = detector.diff(graph, graph2)
    adds = [c for c in changes if c.change_type == ChangeType.DEVICE_ADD]
    assert len(adds) == 1
    assert adds[0].device_id == "dev-new-server"


@pytest.mark.asyncio
async def test_mock_graph_hash_stability(mock_worker):
    """Building the same mock graph twice should produce the same hash."""
    devices1 = mock_worker._mock_discover_devices()
    graph1 = mock_worker._mock_build_graph(devices1)
    hash1 = graph1.hash()

    devices2 = mock_worker._mock_discover_devices()
    graph2 = mock_worker._mock_build_graph(devices2)
    hash2 = graph2.hash()

    assert hash1 == hash2


def test_worker_status_returns_dict(mock_worker):
    """The status() method should return a structured dict."""
    status = mock_worker.status()
    assert "running" in status
    assert "mock_mode" in status
    assert "site_id" in status
    assert "stats" in status
    assert status["mock_mode"] is True
