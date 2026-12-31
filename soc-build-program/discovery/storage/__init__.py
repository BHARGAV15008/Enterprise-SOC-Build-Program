"""discovery.storage — Topology persistence in TimescaleDB.

Stores device inventory, links, snapshots, and changes.
"""
from .storage import TopologyStorage
from . import migrations

__all__ = ["TopologyStorage", "migrations"]
