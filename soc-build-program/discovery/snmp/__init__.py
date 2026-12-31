"""discovery.snmp — SNMP v1/v2c/v3 pollers for topology MIBs.

Modules:
  - client: SNMP session management (v2c default, v3 supported)
  - mibs: OID constants for LLDP, CDP, BRIDGE, ARP, BGP, OSPF, IF
  - pollers: per-MIB poller functions (LLDP, CDP, Bridge, ARP, BGP, OSPF, sysDescr)
"""
from .client import SNMPClient, SNMPConfig, AuthError
from .pollers import (
    PollLLDP, PollCDP, PollBridgeTable, PollARPTable, PollBGP, PollOSPF,
    PollSysDescr, PollInterfaces,
)

__all__ = [
    "SNMPClient", "SNMPConfig", "AuthError",
    "PollLLDP", "PollCDP", "PollBridgeTable", "PollARPTable",
    "PollBGP", "PollOSPF", "PollSysDescr", "PollInterfaces",
]
