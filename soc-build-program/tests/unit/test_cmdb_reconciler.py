"""tests.unit.test_cmdb_reconciler — Asset inventory reconciliation tests."""
from __future__ import annotations

import csv
import tempfile
from pathlib import Path

import pytest

from discovery.cmdb.reconciler import CMDBReconciler
from discovery.subnet_scanner.scanner import DiscoveredDevice


@pytest.fixture
def cmdb_csv(tmp_path: Path) -> Path:
    """Create a temp CMDB CSV with 3 devices."""
    csv_path = tmp_path / "cmdb.csv"
    csv_path.write_text(
        "hostname,ip_address,device_type,vendor,location\n"
        "core-router-01,10.0.0.1,router,cisco,HQ-Datacenter\n"
        "core-switch-01,10.0.0.2,switch,cisco,HQ-Datacenter\n"
        "decommissioned-server,10.0.0.99,server,dell,Old-Office\n"
    )
    return csv_path


@pytest.fixture
def discovered_devices() -> list[DiscoveredDevice]:
    """3 discovered devices: 2 match CMDB, 1 is rogue."""
    return [
        DiscoveredDevice(
            ip_address="10.0.0.1", hostname="core-router-01",
            device_type="router", vendor="cisco", snmp_responds=True,
        ),
        DiscoveredDevice(
            ip_address="10.0.0.2", hostname="core-switch-01",
            device_type="switch", vendor="cisco", snmp_responds=True,
        ),
        DiscoveredDevice(
            ip_address="10.0.0.50", hostname="rogue-device",
            device_type="server", vendor="unknown", snmp_responds=False,
        ),
    ]


def test_reconcile_finds_matches(cmdb_csv, discovered_devices):
    r = CMDBReconciler(str(cmdb_csv))
    result = r.reconcile(discovered_devices)
    assert len(result.matched) == 2  # router + switch matched
    assert len(result.rogue) == 1   # 10.0.0.50


def test_reconcile_finds_decommissioned(cmdb_csv, discovered_devices):
    r = CMDBReconciler(str(cmdb_csv))
    result = r.reconcile(discovered_devices)
    assert len(result.decommissioned) == 1
    assert result.decommissioned[0]["ip_address"] == "10.0.0.99"


def test_reconcile_finds_no_type_mismatches(cmdb_csv, discovered_devices):
    """All matches should have consistent device types."""
    r = CMDBReconciler(str(cmdb_csv))
    result = r.reconcile(discovered_devices)
    assert len(result.mismatched_type) == 0


def test_reconcile_detects_type_mismatch(cmdb_csv):
    """If discovered type differs from CMDB type, flag it."""
    r = CMDBReconciler(str(cmdb_csv))
    discovered = [
        DiscoveredDevice(
            ip_address="10.0.0.1", hostname="core-router-01",
            device_type="switch", vendor="cisco", snmp_responds=True,
        ),
    ]
    result = r.reconcile(discovered)
    assert len(result.mismatched_type) == 1
    assert result.mismatched_type[0]["discovered_type"] == "switch"
    assert result.mismatched_type[0]["cmdb_type"] == "router"


def test_reconcile_with_empty_cmdb(discovered_devices):
    """An empty CMDB should classify all discovered devices as rogue."""
    r = CMDBReconciler(None)
    result = r.reconcile(discovered_devices)
    assert len(result.rogue) == 3
    assert len(result.matched) == 0


def test_reconcile_summary(cmdb_csv, discovered_devices):
    r = CMDBReconciler(str(cmdb_csv))
    result = r.reconcile(discovered_devices)
    summary = result.summary()
    assert summary["matched_count"] == 2
    assert summary["rogue_count"] == 1
    assert summary["decommissioned_count"] == 1
    assert summary["mismatched_type_count"] == 0


def test_reconcile_matches_by_hostname_when_ip_differs(cmdb_csv):
    """If IP changes but hostname is preserved, match by hostname."""
    r = CMDBReconciler(str(cmdb_csv))
    discovered = [
        DiscoveredDevice(
            ip_address="10.0.0.99",  # changed IP
            hostname="core-router-01",  # but same hostname
            device_type="router", vendor="cisco", snmp_responds=True,
        ),
    ]
    result = r.reconcile(discovered)
    assert len(result.matched) == 1
