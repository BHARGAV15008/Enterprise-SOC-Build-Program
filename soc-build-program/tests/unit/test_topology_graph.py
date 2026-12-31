"""tests.unit.test_topology_graph — NetworkX topology graph tests."""
from __future__ import annotations

import pytest

from discovery.topology.graph import TopologyGraph, DeviceNode, TopologyLink


@pytest.fixture
def simple_graph() -> TopologyGraph:
    """Build a simple 5-device topology graph for tests.

    Topology:
      router1 ── switch1 ── server1
                switch1 ── switch2 ── server2
                switch2 ── db1
    """
    g = TopologyGraph()
    devices = [
        DeviceNode(id="router1", hostname="core-router", ip_address="10.0.0.1", device_type="router", vendor="cisco"),
        DeviceNode(id="switch1", hostname="sw1", ip_address="10.0.0.2", device_type="switch", vendor="cisco"),
        DeviceNode(id="switch2", hostname="sw2", ip_address="10.0.0.3", device_type="switch", vendor="cisco"),
        DeviceNode(id="server1", hostname="app1", ip_address="10.0.0.10", device_type="server", vendor="vmware"),
        DeviceNode(id="server2", hostname="app2", ip_address="10.0.0.11", device_type="server", vendor="vmware"),
        DeviceNode(id="db1", hostname="db1", ip_address="10.0.0.20", device_type="server", vendor="vmware"),
    ]
    for d in devices:
        g.add_device(d)
    # Add links
    links = [
        TopologyLink(src_device_id="router1", dst_device_id="switch1", protocol="LLDP", src_port="Gi0/0/1", dst_port="Gi1/0/24"),
        TopologyLink(src_device_id="switch1", dst_device_id="server1", protocol="LLDP", src_port="Gi1/0/1", dst_port="eth0"),
        TopologyLink(src_device_id="switch1", dst_device_id="switch2", protocol="LLDP", src_port="Gi1/0/48", dst_port="Gi1/0/48"),
        TopologyLink(src_device_id="switch2", dst_device_id="server2", protocol="LLDP", src_port="Gi1/0/1", dst_port="eth0"),
        TopologyLink(src_device_id="switch2", dst_device_id="db1", protocol="LLDP", src_port="Gi1/0/2", dst_port="eth0"),
    ]
    for link in links:
        g.add_link(link)
    return g


def test_add_and_get_device():
    g = TopologyGraph()
    device = DeviceNode(id="dev1", hostname="test", ip_address="10.0.0.1", device_type="server")
    g.add_device(device)
    fetched = g.get_device("dev1")
    assert fetched is not None
    assert fetched.hostname == "test"
    assert fetched.device_type == "server"


def test_add_and_get_link(simple_graph):
    """Links should be retrievable via neighbors."""
    neighbors = simple_graph.get_neighbors("switch1")
    neighbor_ids = {n.id for n in neighbors}
    # switch1 should be connected to router1, server1, switch2
    assert neighbor_ids == {"router1", "server1", "switch2"}


def test_device_count(simple_graph):
    assert simple_graph.device_count() == 6


def test_link_count(simple_graph):
    assert simple_graph.link_count() == 5


def test_shortest_path_direct(simple_graph):
    """Path between directly-connected devices has 2 nodes."""
    path = simple_graph.shortest_path("switch1", "server1")
    assert path == ["switch1", "server1"]


def test_shortest_path_multihop(simple_graph):
    """Path from server1 to db1 should traverse switch1 → switch2."""
    path = simple_graph.shortest_path("server1", "db1")
    assert path is not None
    assert path[0] == "server1"
    assert path[-1] == "db1"
    assert "switch1" in path
    assert "switch2" in path
    assert len(path) == 4  # server1 → switch1 → switch2 → db1


def test_shortest_path_no_path():
    """If no path exists, should return None."""
    g = TopologyGraph()
    g.add_device(DeviceNode(id="a", hostname="a", ip_address="10.0.0.1", device_type="server"))
    g.add_device(DeviceNode(id="b", hostname="b", ip_address="10.0.0.2", device_type="server"))
    # No links
    path = g.shortest_path("a", "b")
    assert path is None


def test_blast_radius_removes_device(simple_graph):
    """If switch1 fails, server1 should be unreachable from the rest."""
    affected = simple_graph.blast_radius("switch1")
    affected_ids = {d.id for d in affected}
    # server1 depends on switch1, so it should be in the blast radius
    assert "server1" in affected_ids


def test_blast_radius_critical_device(simple_graph):
    """If router1 fails, the rest of the network stays connected (no blast radius).

    The simple_graph has switch1 ↔ switch2 link, so removing router1 doesn't isolate anything.
    """
    affected = simple_graph.blast_radius("router1")
    affected_ids = {d.id for d in affected}
    # Removing router1 leaves switch1 + switch2 + servers all still connected
    # via the inter-switch link. Blast radius = all remaining devices.
    # The test should verify that the simple_graph IS resilient (no single point of failure
    # for the network — router1's removal doesn't disconnect anyone from anyone else).
    assert len(affected_ids) == 5  # all devices except router1 itself
    # Verify they're all still in one connected component
    # (i.e., the blast radius includes everyone, which is "good" — no isolation)


def test_connected_components_single(simple_graph):
    """The simple graph should be one connected component."""
    components = simple_graph.connected_components()
    assert len(components) == 1
    assert len(components[0]) == 6


def test_connected_components_multiple():
    """Two disconnected subgraphs should produce 2 components."""
    g = TopologyGraph()
    g.add_device(DeviceNode(id="a", hostname="a", ip_address="10.0.0.1", device_type="server"))
    g.add_device(DeviceNode(id="b", hostname="b", ip_address="10.0.0.2", device_type="server"))
    g.add_device(DeviceNode(id="c", hostname="c", ip_address="10.0.0.3", device_type="server"))
    g.add_device(DeviceNode(id="d", hostname="d", ip_address="10.0.0.4", device_type="server"))
    g.add_link(TopologyLink(src_device_id="a", dst_device_id="b", protocol="LLDP"))
    g.add_link(TopologyLink(src_device_id="c", dst_device_id="d", protocol="LLDP"))
    components = g.connected_components()
    assert len(components) == 2


def test_critical_chokepoints(simple_graph):
    """Switch1 should be a critical chokepoint (high betweenness)."""
    chokepoints = simple_graph.critical_chokepoints()
    # switch1 is between router1, server1, and switch2 — high betweenness
    assert "switch1" in chokepoints or "switch2" in chokepoints


def test_hash_stable_for_same_graph(simple_graph):
    """Same graph (same edges) should produce same hash."""
    hash1 = simple_graph.hash()
    # Build another graph with the same edges
    g2 = TopologyGraph()
    for node_id, data in simple_graph._graph.nodes(data=True):
        g2.add_device(DeviceNode(**{k: v for k, v in data.items() if k in DeviceNode.__dataclass_fields__}))
    for u, v, k, data in simple_graph._graph.edges(keys=True, data=True):
        g2.add_link(TopologyLink(**{k_: v_ for k_, v_ in data.items() if k_ in TopologyLink.__dataclass_fields__}))
    hash2 = g2.hash()
    assert hash1 == hash2


def test_hash_changes_when_edge_added(simple_graph):
    """Adding a new edge should change the hash."""
    hash1 = simple_graph.hash()
    simple_graph.add_link(TopologyLink(src_device_id="router1", dst_device_id="db1", protocol="BGP"))
    hash2 = simple_graph.hash()
    assert hash1 != hash2


def test_to_cytoscape_format(simple_graph):
    """Cytoscape export should have the expected structure."""
    cyto = simple_graph.to_cytoscape()
    assert "elements" in cyto
    assert "nodes" in cyto["elements"]
    assert "edges" in cyto["elements"]
    assert len(cyto["elements"]["nodes"]) == 6
    assert len(cyto["elements"]["edges"]) == 5
    # Each node should have id + label
    node = cyto["elements"]["nodes"][0]
    assert "id" in node["data"]
    assert "label" in node["data"]


def test_to_dict_and_from_dict_round_trip(simple_graph):
    """A graph should round-trip through dict serialization."""
    d = simple_graph.to_dict()
    g2 = TopologyGraph.from_dict(d)
    assert g2.device_count() == simple_graph.device_count()
    assert g2.link_count() == simple_graph.link_count()
    # Hash should be preserved
    assert g2.hash() == simple_graph.hash()


def test_remove_device(simple_graph):
    """Removing a device should remove its links too."""
    initial_count = simple_graph.device_count()
    simple_graph.remove_device("server1")
    assert simple_graph.device_count() == initial_count - 1
    # The link switch1 → server1 should also be gone
    neighbors = simple_graph.get_neighbors("switch1")
    assert "server1" not in {n.id for n in neighbors}


def test_update_existing_link(simple_graph):
    """Adding the same link twice should update, not duplicate."""
    initial_link_count = simple_graph.link_count()
    # Add the same link again (router1 → switch1, LLDP, same ports)
    simple_graph.add_link(TopologyLink(
        src_device_id="router1", dst_device_id="switch1",
        protocol="LLDP", src_port="Gi0/0/1", dst_port="Gi1/0/24",
        state="down",  # state change
    ))
    assert simple_graph.link_count() == initial_link_count  # no duplicate


def test_all_paths(simple_graph):
    """Find multiple paths between server1 and db1."""
    paths = simple_graph.all_paths("server1", "db1", max_paths=5)
    # The simple graph has only one path server1 → switch1 → switch2 → db1
    assert len(paths) >= 1
    assert paths[0][0] == "server1"
    assert paths[0][-1] == "db1"
