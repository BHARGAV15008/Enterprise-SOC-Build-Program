"""discovery.gnmi — gNMI (gRPC Network Management Interface) subscription client.

gNMI is the modern replacement for SNMP polling. Instead of periodic GETBULK
walks, the client subscribes to a stream of updates pushed by the device.
Supported by: Cisco IOS-XE 16+, Juniper Junos 18+, Arista EOS 4.22+,
Nokia SR OS, and modern white-box switches.

Advantages over SNMP:
  - Push-based (no polling overhead)
  - Structured data (protobuf, not OID trees)
  - Sub-second updates (vs. 60s polling interval)
  - Native streaming (no GETBULK walk needed)
  - Path-based (XPath-like, not numeric OIDs)
"""
from .client import GNMIClient, GNMIConfig, GNMISubscription, GNMIUpdate
from .paths import COMMON_PATHS, get_path_for_metric

__all__ = [
    "GNMIClient", "GNMIConfig", "GNMISubscription", "GNMIUpdate",
    "COMMON_PATHS", "get_path_for_metric",
]
