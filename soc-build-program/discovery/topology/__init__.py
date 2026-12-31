"""discovery.topology — Network graph builder using NetworkX.

Combines LLDP/CDP/Bridge/ARP/BGP/OSPF data into a unified dependency graph.
Computes blast radius, shortest paths, and detects topology changes.
"""
from .graph import TopologyGraph, DeviceNode, TopologyLink
from .change_detector import ChangeDetector, TopologyChange

__all__ = [
    "TopologyGraph", "DeviceNode", "TopologyLink",
    "ChangeDetector", "TopologyChange",
]
