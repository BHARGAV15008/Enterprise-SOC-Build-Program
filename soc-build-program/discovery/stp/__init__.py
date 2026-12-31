"""discovery.stp — STP (Spanning Tree Protocol) root bridge monitoring.

Monitors STP root bridge changes and detects potential network loops.
Uses vendor-specific MIBs:
  - BRIDGE-MIB::dot1dStp (standard — root bridge, root port, root path cost)
  - CISCO-STP-EXTENSIONS-MIB (Cisco-specific — BPDU guard, loop guard)
"""
from .monitor import STPMonitor, STPBridge, STPRootChange

__all__ = ["STPMonitor", "STPBridge", "STPRootChange"]
