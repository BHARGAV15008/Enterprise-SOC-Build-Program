"""discovery.gnmi.paths — Common gNMI paths for network device telemetry.

gNMI uses XPath-like paths instead of OIDs. These map to the same
metrics that SNMP polls, but via structured paths.
"""
from __future__ import annotations

# Common gNMI paths organized by metric category
COMMON_PATHS = {
    # Interface metrics
    "interface.in.bytes": "/interfaces/interface[name={iface}]/state/counters/in-octets",
    "interface.out.bytes": "/interfaces/interface[name={iface}]/state/counters/out-octets",
    "interface.in.packets": "/interfaces/interface[name={iface}]/state/counters/in-unicast-pkts",
    "interface.out.packets": "/interfaces/interface[name={iface}]/state/counters/out-unicast-pkts",
    "interface.in.errors": "/interfaces/interface[name={iface}]/state/counters/in-errors",
    "interface.out.errors": "/interfaces/interface[name={iface}]/state/counters/out-errors",
    "interface.oper.status": "/interfaces/interface[name={iface}]/state/oper-status",
    "interface.admin.status": "/interfaces/interface[name={iface}]/state/admin-status",
    "interface.speed": "/interfaces/interface[name={iface}]/state/speed",

    # CPU / Memory
    "cpu.usage": "/components/component[name={comp}]/cpu/utilization/state/instant",
    "memory.used": "/components/component[name={comp}]/memory/state/used",
    "memory.free": "/components/component[name={comp}}/memory/state/free",
    "memory.total": "/components/component[name={comp}]/memory/state/physical",

    # BGP
    "bgp.peer.state": "/network-instances/network-instance/protocols/protocol/bgp/neighbors/neighbor[neighbor-address={peer}]/state/session-state",
    "bgp.peer.rx.update": "/network-instances/network-instance/protocols/protocol/bgp/neighbors/neighbor[neighbor-address={peer}]/state/messages/received/update/last-notification-time",

    # System
    "system.hostname": "/system/config/hostname",
    "system.uptime": "/system/state/last-configuration-time",
    "system.os.version": "/system/state/software-version",
}


def get_path_for_metric(metric_name: str, iface: str = "", comp: str = "CPU", peer: str = "") -> str | None:
    """Get the gNMI path for a given metric name.

    Args:
        metric_name: e.g., "interface.in.bytes", "cpu.usage"
        iface: interface name (e.g., "eth0", "GigabitEthernet0/0/1")
        comp: component name for CPU/memory (default: "CPU")
        peer: BGP peer address

    Returns: gNMI path string, or None if the metric is not supported.
    """
    path_template = COMMON_PATHS.get(metric_name)
    if not path_template:
        return None
    try:
        return path_template.format(iface=iface, comp=comp, peer=peer)
    except KeyError:
        return path_template
