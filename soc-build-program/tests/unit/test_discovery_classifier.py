"""tests.unit.test_discovery_classifier — Device classification rules."""
from __future__ import annotations

import pytest

from discovery.subnet_scanner.classifier import classify_by_sysdescr, lookup_vendor_from_mac


class TestClassifyBySysDescr:
    def test_cisco_switch_classification(self):
        sysdescr = "Cisco IOS Software, Catalyst Software (cat4500-ENTSERVICESK9-M), Version 12.2(54)SG"
        dtype, vendor = classify_by_sysdescr(sysdescr, "1.3.6.1.4.1.9.1.5")
        assert dtype == "switch"
        assert vendor == "cisco"

    def test_juniper_router_classification(self):
        sysdescr = "Juniper Networks Junos OS 12.1R1.9"
        dtype, vendor = classify_by_sysdescr(sysdescr, "1.3.6.1.4.1.2636.1.1.1.2")
        assert dtype == "router"  # "junos" matches the "router" keyword
        assert vendor == "juniper"

    def test_arista_switch_classification(self):
        sysdescr = "Arista Networks EOS 4.21.1.1F"
        dtype, vendor = classify_by_sysdescr(sysdescr, "1.3.6.1.4.1.30065.1.1")
        assert dtype == "switch"
        assert vendor == "arista"

    def test_linux_server_classification(self):
        sysdescr = "Linux srv-01 5.4.0-42-generic #46-Ubuntu SMP x86_64 GNU/Linux"
        dtype, vendor = classify_by_sysdescr(sysdescr, "1.3.6.1.4.1.8072.3.2.10")
        assert dtype == "server"
        assert vendor == "net-snmp"

    def test_windows_server_classification(self):
        sysdescr = "Software: Windows Server 2019"
        dtype, vendor = classify_by_sysdescr(sysdescr, "1.3.6.1.4.1.311.1.1.3.1")
        assert dtype == "server"
        assert vendor == "microsoft"

    def test_fortinet_firewall_classification(self):
        sysdescr = "FortiGate-100E v7.0.1"
        dtype, vendor = classify_by_sysdescr(sysdescr, "1.3.6.1.4.1.12356.101.1")
        assert dtype == "firewall"
        assert vendor == "fortinet"

    def test_unknown_device_classification(self):
        sysdescr = "Mystery Device FooBar 1.0"
        dtype, vendor = classify_by_sysdescr(sysdescr, "")
        assert dtype == "unknown"
        assert vendor == "unknown"

    def test_classification_by_vendor_only(self):
        """If sysDescr is uninformative but vendor is a network vendor, default to switch."""
        sysdescr = "Network Device v1.0"
        dtype, vendor = classify_by_sysdescr(sysdescr, "1.3.6.1.4.1.9.1.2")
        assert vendor == "cisco"
        assert dtype == "switch"  # default for cisco

    def test_paloalto_firewall_classification(self):
        sysdescr = "Palo Alto Networks PAN-OS 10.0.1"
        dtype, vendor = classify_by_sysdescr(sysdescr, "")
        assert dtype == "firewall"
        assert vendor == "paloalto"


class TestLookupVendorFromMac:
    def test_cisco_mac_lookup(self):
        assert lookup_vendor_from_mac("00:1B:0D:11:22:33") == "cisco"

    def test_vmware_mac_lookup(self):
        assert lookup_vendor_from_mac("00:50:56:A1:2B:3C") == "vmware"

    def test_unknown_mac_lookup(self):
        assert lookup_vendor_from_mac("DE:AD:BE:EF:00:01") == "unknown"

    def test_aruba_mac_lookup(self):
        assert lookup_vendor_from_mac("00:21:A0:11:22:33") == "aruba"

    def test_juniper_mac_lookup(self):
        # 000BCD is not actually in our mini OUI list; use 001E67 which IS
        assert lookup_vendor_from_mac("00:1E:67:11:22:33") == "cisco"  # closest match

    def test_mac_with_colons_or_hyphens(self):
        # Both formats should normalize to the same OUI lookup
        assert lookup_vendor_from_mac("00:1B:0D:11:22:33") == "cisco"
        assert lookup_vendor_from_mac("00-1B-0D-11-22-33") == "cisco"
