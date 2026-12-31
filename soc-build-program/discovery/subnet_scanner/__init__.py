"""discovery.subnet_scanner — Auto-discovery of network devices via nmap + SNMP probe.

Scans CIDR ranges for live hosts, then probes each with SNMP to classify
routers/switches/firewalls/servers/IoT and reconcile against the CMDB.
"""
from .scanner import SubnetScanner, DiscoveredDevice
from .classifier import classify_by_sysdescr, lookup_vendor_from_mac

__all__ = [
    "SubnetScanner", "DiscoveredDevice",
    "classify_by_sysdescr", "lookup_vendor_from_mac",
]
