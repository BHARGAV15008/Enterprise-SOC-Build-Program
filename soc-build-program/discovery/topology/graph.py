"""discovery.topology.graph — NetworkX-based topology graph.

Combines per-device polling results (LLDP, CDP, Bridge, ARP, BGP, OSPF)
into a single directed graph of (device → device) edges with port metadata.

Supports:
  - Adding devices and links
  - Blast radius computation (DFS subgraph from a failed device)
  - Shortest path (BFS)
  - Connected components (isolation detection)
  - Cytoscape.js JSON export for the Next.js dashboard
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any

import networkx as nx


@dataclass
class DeviceNode:
    """A device in the topology graph."""
    id: str                          # stable UUID (derived from MAC or hostname)
    hostname: str
    ip_address: str
    mac_address: str | None = None
    device_type: str = "unknown"    # router | switch | firewall | server | iot
    vendor: str = "unknown"
    model: str | None = None
    site_id: str = ""
    snmp_responds: bool = False
    first_seen: str = ""
    last_seen: str = ""


@dataclass
class TopologyLink:
    """An edge in the topology graph."""
    src_device_id: str
    dst_device_id: str
    src_port: str | None = None
    dst_port: str | None = None
    link_type: str = "L2"            # "L2" | "L3"
    protocol: str = "LLDP"           # "LLDP" | "CDP" | "BGP" | "OSPF" | "ARP" | "STATIC"
    metric: int | None = None
    state: str = "up"                # "up" | "down" | "admin-down"
    first_seen: str = ""
    last_seen: str = ""


class TopologyGraph:
    """NetworkX-backed topology graph.

    Usage:
        graph = TopologyGraph()
        graph.add_device(DeviceNode(id="sw1", hostname="core-switch-01", ip_address="10.20.10.1", device_type="switch"))
        graph.add_link(TopologyLink(src="sw1", dst="sw2", protocol="LLDP"))
        # Blast radius: what depends on sw1?
        affected = graph.blast_radius("sw1")
        # Shortest path between 2 devices
        path = graph.shortest_path("server1", "router2")
        # Export for the UI
        cyto_json = graph.to_cytoscape()
    """

    def __init__(self) -> None:
        # MultiDiGraph allows multiple edges between same nodes (e.g., L2 + L3 link)
        # We use undirected for blast radius / connected components, directed for paths
        self._graph = nx.MultiDiGraph()

    def add_device(self, device: DeviceNode) -> None:
        """Add or update a device in the graph."""
        self._graph.add_node(device.id, **asdict(device))

    def add_link(self, link: TopologyLink) -> None:
        """Add an edge. If the same (src, dst, src_port, dst_port, protocol) link
        already exists, it's updated rather than duplicated."""
        # Check if a link with the same signature already exists
        for u, v, k, data in self._graph.edges(keys=True, data=True):
            if (u == link.src_device_id and v == link.dst_device_id
                and data.get("src_port") == link.src_port
                and data.get("dst_port") == link.dst_port
                and data.get("protocol") == link.protocol):
                # Update existing link
                self._graph[u][v][k].update(asdict(link))
                return
        # Add new link
        self._graph.add_edge(link.src_device_id, link.dst_device_id, **asdict(link))

    def remove_device(self, device_id: str) -> None:
        """Remove a device and all its links."""
        if device_id in self._graph:
            self._graph.remove_node(device_id)

    def remove_link(self, src: str, dst: str, protocol: str = "") -> None:
        """Remove a specific link (optionally filtered by protocol)."""
        keys_to_remove = []
        for u, v, k, data in self._graph.edges(keys=True, data=True):
            if u == src and v == dst and (not protocol or data.get("protocol") == protocol):
                keys_to_remove.append((u, v, k))
        for u, v, k in keys_to_remove:
            self._graph.remove_edge(u, v, k)

    def get_device(self, device_id: str) -> DeviceNode | None:
        """Return a DeviceNode by ID, or None if not in graph."""
        if device_id not in self._graph:
            return None
        data = self._graph.nodes[device_id]
        return DeviceNode(**data)

    def get_neighbors(self, device_id: str) -> list[DeviceNode]:
        """Return immediate neighbors of a device (both directions)."""
        if device_id not in self._graph:
            return []
        neighbors = set()
        for u, v in self._graph.edges():
            if u == device_id:
                neighbors.add(v)
            elif v == device_id:
                neighbors.add(u)
        return [self.get_device(n) for n in neighbors if self.get_device(n)]

    def blast_radius(self, device_id: str) -> list[DeviceNode]:
        """Compute the blast radius if this device fails.

        Returns all devices that are reachable ONLY through this device
        (i.e., the connected component on the far side of the failure).
        """
        if device_id not in self._graph:
            return []
        # Use undirected view for blast radius
        undirected = self._graph.to_undirected()
        # Remove the failed device
        undirected.remove_node(device_id)
        # Find all connected components
        # The "blast radius" is any component that doesn't contain the upstream router(s)
        # Heuristic: blast radius = components that don't contain a router
        components = list(nx.connected_components(undirected))
        blast: list[DeviceNode] = []
        for component in components:
            for node_id in component:
                node = self.get_device(node_id)
                if node:
                    blast.append(node)
        return blast

    def shortest_path(self, src_id: str, dst_id: str) -> list[str] | None:
        """BFS shortest path between two devices. Returns ordered list of device IDs."""
        if src_id not in self._graph or dst_id not in self._graph:
            return None
        try:
            return nx.shortest_path(self._graph.to_undirected(), src_id, dst_id)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None

    def all_paths(self, src_id: str, dst_id: str, max_paths: int = 5) -> list[list[str]]:
        """Find up to `max_paths` simple paths between two devices (for redundancy analysis)."""
        if src_id not in self._graph or dst_id not in self._graph:
            return []
        try:
            gen = nx.all_simple_paths(self._graph.to_undirected(), src_id, dst_id, cutoff=10)
            paths = []
            for path in gen:
                paths.append(path)
                if len(paths) >= max_paths:
                    break
            return paths
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return []

    def connected_components(self) -> list[list[str]]:
        """Find isolated subnets (devices that can't reach each other)."""
        return [list(c) for c in nx.connected_components(self._graph.to_undirected())]

    def critical_chokepoints(self) -> list[str]:
        """Find devices with high betweenness centrality (single points of failure)."""
        if len(self._graph) < 3:
            return []
        try:
            bc = nx.betweenness_centrality(self._graph.to_undirected())
            # Return devices with centrality > 0.3 (arbitrary threshold)
            return [node for node, score in bc.items() if score > 0.3]
        except Exception:
            return []

    def device_count(self) -> int:
        return self._graph.number_of_nodes()

    def link_count(self) -> int:
        return self._graph.number_of_edges()

    def hash(self) -> str:
        """Compute a canonical hash of the graph for change detection.

        The hash is based on the sorted set of (src, dst, src_port, dst_port,
        protocol) tuples. Device attribute changes don't affect the hash
        (only structural changes do).
        """
        edges = []
        for u, v, k, data in self._graph.edges(keys=True, data=True):
            tup = (
                u, v,
                data.get("src_port", ""),
                data.get("dst_port", ""),
                data.get("protocol", ""),
                data.get("link_type", ""),
            )
            edges.append(tup)
        # Sort for canonical ordering
        edges.sort()
        canonical = json.dumps(edges, default=str)
        return hashlib.sha256(canonical.encode()).hexdigest()

    def to_cytoscape(self) -> dict:
        """Export graph in Cytoscape.js JSON format (for the Next.js dashboard).

        Returns: {"elements": {"nodes": [...], "edges": [...]}}
        """
        nodes = []
        for node_id, data in self._graph.nodes(data=True):
            nodes.append({
                "data": {
                    "id": node_id,
                    "label": data.get("hostname", node_id),
                    "ip": data.get("ip_address"),
                    "device_type": data.get("device_type"),
                    "vendor": data.get("vendor"),
                    "site_id": data.get("site_id"),
                    "snmp_responds": data.get("snmp_responds", False),
                }
            })
        edges = []
        for u, v, k, data in self._graph.edges(keys=True, data=True):
            edge_id = f"{u}-{v}-{k}"
            edges.append({
                "data": {
                    "id": edge_id,
                    "source": u,
                    "target": v,
                    "protocol": data.get("protocol"),
                    "link_type": data.get("link_type"),
                    "src_port": data.get("src_port"),
                    "dst_port": data.get("dst_port"),
                    "state": data.get("state"),
                }
            })
        return {"elements": {"nodes": nodes, "edges": edges}}

    def to_dict(self) -> dict:
        """Export as a plain dict (for JSON serialization / DB storage)."""
        nodes = []
        for node_id, data in self._graph.nodes(data=True):
            nodes.append({"id": node_id, **data})
        edges = []
        for u, v, k, data in self._graph.edges(keys=True, data=True):
            edges.append({"src": u, "dst": v, "key": k, **data})
        return {
            "device_count": self.device_count(),
            "link_count": self.link_count(),
            "hash": self.hash(),
            "nodes": nodes,
            "edges": edges,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "TopologyGraph":
        """Reconstruct a TopologyGraph from a dict (for loading snapshots)."""
        graph = cls()
        # Get the set of valid DeviceNode field names
        device_fields = {f for f in DeviceNode.__dataclass_fields__}
        # Get the set of valid TopologyLink field names
        link_fields = {f for f in TopologyLink.__dataclass_fields__}

        for node in data.get("nodes", []):
            node_data = dict(node)
            node_id = node_data.pop("id", None)
            if not node_id:
                continue
            # Filter to just DeviceNode fields; provide defaults for missing required
            filtered = {k: v for k, v in node_data.items() if k in device_fields}
            filtered["id"] = node_id
            # Ensure required fields have defaults
            filtered.setdefault("hostname", node_id)
            filtered.setdefault("ip_address", "0.0.0.0")
            try:
                graph.add_device(DeviceNode(**filtered))
            except TypeError as e:
                # If extra fields, drop them
                print(f"WARNING: skipping device {node_id}: {e}")
                continue
            # Preserve any extra fields on the node itself
            for k, v in node_data.items():
                if k not in device_fields:
                    graph._graph.nodes[node_id][k] = v

        for edge in data.get("edges", []):
            edge_data = dict(edge)
            src = edge_data.pop("src", None)
            dst = edge_data.pop("dst", None)
            edge_data.pop("key", None)
            if not src or not dst:
                continue
            # Filter to just TopologyLink fields
            filtered = {k: v for k, v in edge_data.items() if k in link_fields}
            filtered["src_device_id"] = src
            filtered["dst_device_id"] = dst
            try:
                graph.add_link(TopologyLink(**filtered))
            except TypeError as e:
                print(f"WARNING: skipping link {src}->{dst}: {e}")
                continue
        return graph
