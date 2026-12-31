"""discovery.cmdb.reconciler — Compare discovered devices against CMDB."""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..subnet_scanner.scanner import DiscoveredDevice


@dataclass
class ReconciliationResult:
    """Result of comparing discovered devices vs CMDB."""
    matched: list[dict] = field(default_factory=list)        # in both
    rogue: list[dict] = field(default_factory=list)          # discovered but not in CMDB
    decommissioned: list[dict] = field(default_factory=list) # in CMDB but not discovered
    mismatched_type: list[dict] = field(default_factory=list) # type differs

    def summary(self) -> dict:
        return {
            "matched_count": len(self.matched),
            "rogue_count": len(self.rogue),
            "decommissioned_count": len(self.decommissioned),
            "mismatched_type_count": len(self.mismatched_type),
        }


class CMDBReconciler:
    """Reconcile discovered devices against a CMDB export.

    Supports CSV input (the most common CMDB export format). For ServiceNow
    API access, subclass and override `load_cmdb_devices()`.

    Expected CSV columns: hostname, ip_address, device_type, vendor, location.
    Extra columns are preserved in the matched dict.
    """

    def __init__(self, cmdb_csv_path: str | None = None):
        self.cmdb_csv_path = cmdb_csv_path

    def load_cmdb_devices(self) -> list[dict]:
        """Load devices from the CMDB CSV. Returns list of dicts."""
        if not self.cmdb_csv_path:
            return []
        path = Path(self.cmdb_csv_path)
        if not path.exists():
            return []
        devices: list[dict] = []
        with path.open() as f:
            reader = csv.DictReader(f)
            for row in reader:
                devices.append(dict(row))
        return devices

    def reconcile(self, discovered: list[DiscoveredDevice]) -> ReconciliationResult:
        """Compare discovered devices against the CMDB.

        Matches by IP address first (most reliable), then by hostname.
        """
        cmdb_devices = self.load_cmdb_devices()
        cmdb_by_ip = {d.get("ip_address", "").strip(): d for d in cmdb_devices if d.get("ip_address")}
        cmdb_by_hostname = {d.get("hostname", "").strip().lower(): d for d in cmdb_devices if d.get("hostname")}

        result = ReconciliationResult()
        matched_ips = set()
        matched_hostnames = set()

        # Find matches + rogues
        for dev in discovered:
            ip_match = cmdb_by_ip.get(dev.ip_address.strip())
            host_match = cmdb_by_hostname.get((dev.hostname or "").strip().lower()) if dev.hostname else None
            if ip_match:
                result.matched.append({
                    "discovered": {"ip_address": dev.ip_address, "hostname": dev.hostname,
                                   "device_type": dev.device_type, "vendor": dev.vendor,
                                   "mac_address": dev.mac_address},
                    "cmdb": ip_match,
                })
                matched_ips.add(dev.ip_address)
                # Check for type mismatch
                cmdb_type = (ip_match.get("device_type") or "").lower().strip()
                if cmdb_type and dev.device_type != "unknown" and cmdb_type != dev.device_type:
                    result.mismatched_type.append({
                        "ip_address": dev.ip_address,
                        "discovered_type": dev.device_type,
                        "cmdb_type": cmdb_type,
                    })
            elif host_match:
                result.matched.append({
                    "discovered": {"ip_address": dev.ip_address, "hostname": dev.hostname,
                                   "device_type": dev.device_type, "vendor": dev.vendor},
                    "cmdb": host_match,
                })
                if dev.hostname:
                    matched_hostnames.add(dev.hostname.lower())
            else:
                result.rogue.append({
                    "ip_address": dev.ip_address,
                    "hostname": dev.hostname,
                    "device_type": dev.device_type,
                    "vendor": dev.vendor,
                    "mac_address": dev.mac_address,
                })

        # Find decommissioned (in CMDB but not discovered)
        for cmdb_dev in cmdb_devices:
            ip = cmdb_dev.get("ip_address", "").strip()
            hostname = (cmdb_dev.get("hostname") or "").strip().lower()
            if ip and ip not in matched_ips and hostname not in matched_hostnames:
                result.decommissioned.append(cmdb_dev)

        return result
