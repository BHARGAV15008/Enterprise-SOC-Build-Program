"""discovery.subnet_scanner.classifier — Device classification rules.

Classifies a discovered device as router/switch/firewall/server/iot/unknown
based on sysDescr keywords, sysObjectID enterprise OIDs, and MIB presence.
"""
from __future__ import annotations


# Vendor → enterprise OID mapping (sysObjectID prefix → vendor)
ENTERPRISE_OIDS = {
    "1.3.6.1.4.1.9":      "cisco",
    "1.3.6.1.4.1.11":     "hp",
    "1.3.6.1.4.1.2636":   "juniper",
    "1.3.6.1.4.1.30065":  "arista",
    "1.3.6.1.4.1.8072":   "net-snmp",
    "1.3.6.1.4.1.311":    "microsoft",
    "1.3.6.1.4.1.1991":   "foundry-brocade",
    "1.3.6.1.4.1.4596":   "fortinet",
    "1.3.6.1.4.1.562":    "motorola",
    "1.3.6.1.4.1.11.2.3.7": "hp-ux",
    "1.3.6.1.4.1.42":     "sun",
    "1.3.6.1.4.1.343":    "dell",
    "1.3.6.1.4.1.674":    "dell-emc",
    "1.3.6.1.4.1.705":    "nortel",
    "1.3.6.1.4.1.318":   "apc",
    "1.3.6.1.4.1.232":   "compaq",
    "1.3.6.1.4.1.2":     "ibm",
    "1.3.6.1.4.1.3":     "sg",
    "1.3.6.1.4.1.23":    "sgi",
}

# sysDescr keyword → device_type (case-insensitive substring match)
SYSDESCR_KEYWORDS = [
    ("router",       ["ios xr", "junos", "routeros", "vyatta"]),
    ("switch",       ["catalyst", "nexus", "ex-series", "procurve", "fastiron", "mlnx"]),
    ("firewall",     ["asa", "fortigate", "palo alto", "checkpoint", "sonicwall", "pfsense", "junos srx"]),
    ("wireless",     ["wlc", "aruba", "meraki", "ruckus", "aerohive"]),
    ("server",       ["linux", "windows", "ubuntu", "debian", "centos", "redhat", "freebsd", "openbsd"]),
    ("iot",          ["printer", "cam", "thermostat", "smart"]),
    ("hypervisor",   ["vmware", "xen", "kvm", "proxmox", "hyper-v"]),
]


def classify_by_sysdescr(sys_descr: str, sys_object_id: str = "") -> tuple[str, str]:
    """Classify a device by sysDescr + sysObjectID.

    Returns (device_type, vendor). Vendor defaults to "unknown" if not found.
    """
    sys_descr_lower = sys_descr.lower()
    vendor = ""
    # First: vendor from sysObjectID
    for prefix, v in ENTERPRISE_OIDS.items():
        if sys_object_id.startswith(prefix):
            vendor = v
            break
    # Fallback: vendor from sysDescr
    if not vendor:
        for v, keywords in [
            ("cisco",    ["cisco", "ios", "catalyst", "nexus", "asa"]),
            ("juniper",  ["junos", "juniper"]),
            ("arista",   ["arista", "eos"]),
            ("linux",    ["linux", "ubuntu", "debian", "centos", "redhat"]),
            ("microsoft",["windows"]),
            ("fortinet", ["fortigate", "fortios"]),
            ("paloalto", ["paloalto", "pan-os"]),
        ]:
            if any(kw in sys_descr_lower for kw in keywords):
                vendor = v
                break
    if not vendor:
        vendor = "unknown"

    # Device type: scan keywords in priority order
    device_type = "unknown"
    for dtype, keywords in SYSDESCR_KEYWORDS:
        if any(kw in sys_descr_lower for kw in keywords):
            device_type = dtype
            break

    # If still unknown, infer from vendor (e.g., Cisco+network = likely switch/router)
    if device_type == "unknown" and vendor in ("cisco", "juniper", "arista", "foundry-brocade"):
        device_type = "switch"  # default for network vendors
    return device_type, vendor


def lookup_vendor_from_mac(mac_address: str) -> str:
    """Look up vendor from MAC OUI (first 3 octets).

    Returns the vendor name or "unknown" if not in the bundled OUI list.
    Accepts MAC addresses in colon or hyphen format (e.g., "00:1B:0D:..." or "00-1B-0D-...").
    """
    # Normalize: strip non-hex chars and take first 6 hex chars (3 octets)
    cleaned = mac_address.upper().replace(":", "").replace("-", "").replace(".", "")
    if len(cleaned) < 6:
        return "unknown"
    oui = cleaned[:6]
    # Bundled mini-OUI list (top 50 vendors by volume)
    OUI_TABLE = {
        "001122": "cisco",      "001B0D": "cisco",
        "001B0C": "yahoo",      "000C29": "vmware",
        "001C42": "parallels", "000569": "vmware",
        "080027": "virtualbox","005056": "vmware",
        "001E67": "cisco",      "001E4F": "cisco",
        "001E13": "cisco",      "001818": "cisco",
        "0016C8": "cisco",      "0011BC": "cisco",
        "00226B": "cisco",      "002111": "cisco",
        "000BCD": "dell",        "001C23": "dell",
        "000EA6": "intel",       "000732": "samsung",
        "001B21": "intel",       "000C76": "microsoft",
        "00125F": "intel",       "F45EAB": "cisco-meraki",
        "000CCE": "cisco-meraki","001D0F": "cisco-meraki",
        "0021A0": "aruba",       "002473": "aruba",
        "000B86": "juniper",     "000585": "juniper",
        "002608": "arista",      "0C8226": "arista",
        "F8C02F": "arista",      "001998": "apple",
        "ACDE48": "apple",       "001AA0": "fortinet",
        "0009F3": "fortinet",    "001B2F": "paloalto",
    }
    return OUI_TABLE.get(oui, "unknown")
