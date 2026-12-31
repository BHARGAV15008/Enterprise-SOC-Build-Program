"""discovery.subnet_scanner.scanner — Subnet auto-discovery via nmap + SNMP probe.

Procedure per subnet:
  1. nmap -sn (ping sweep) for live hosts
  2. SNMP sysDescr GET against each live host (port 161/UDP)
  3. Classify device (router/switch/firewall/server/iot)
  4. OUI lookup for vendor (where MAC discoverable via ARP)
  5. Return list of DiscoveredDevice

Designed to be idempotent: re-scanning the same subnet returns the same results
(assuming no device additions/removals).
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import socket
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from ..snmp import SNMPClient, SNMPConfig
from ..snmp.pollers import PollSysDescr
from .classifier import classify_by_sysdescr, lookup_vendor_from_mac


@dataclass
class DiscoveredDevice:
    ip_address: str
    mac_address: str | None = None
    hostname: str | None = None
    device_type: str = "unknown"          # router | switch | firewall | server | iot | unknown
    vendor: str = "unknown"
    sys_descr: str | None = None
    sys_object_id: str | None = None
    snmp_responds: bool = False
    discovered_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class SubnetScanner:
    """Auto-discovers devices in a CIDR range.

    Usage:
        scanner = SubnetScanner()
        devices = await scanner.scan_subnet("10.20.10.0/24", site_id="hq-datacenter")
        for d in devices:
            print(f"{d.ip_address} ({d.device_type}, {d.vendor})")
    """

    def __init__(self, snmp_community: str = "public", snmp_timeout: float = 2.0, snmp_retries: int = 1):
        self.snmp_community = snmp_community
        self.snmp_timeout = snmp_timeout
        self.snmp_retries = snmp_retries
        # Lazy init nmap
        self._nmap = None

    async def scan_subnet(self, cidr: str, site_id: str = "") -> list[DiscoveredDevice]:
        """Scan a CIDR range and return discovered devices.

        Uses nmap for ping sweep (if available) and SNMP probe for classification.
        Falls back to a pure-Python ping sweep if nmap is not installed.
        """
        # Generate IP list (limit to /24 max for safety; larger subnets should be split)
        net = ipaddress.ip_network(cidr, strict=False)
        # For /16+ subnets, sample the first 256 hosts (avoid scanning 65k hosts)
        if net.num_addresses > 256:
            ips = [str(net.network_address + i) for i in range(256)]
        else:
            ips = [str(ip) for ip in net.hosts()]

        # Phase 1: ping sweep (find live hosts)
        live_hosts = await self._ping_sweep(ips)

        # Phase 2: SNMP probe each live host in parallel (limited concurrency)
        discovered: list[DiscoveredDevice] = []
        semaphore = asyncio.Semaphore(20)  # max 20 concurrent SNMP probes

        async def probe_host(ip: str) -> DiscoveredDevice | None:
            async with semaphore:
                return await self._snmp_probe(ip, site_id)

        tasks = [probe_host(ip) for ip in live_hosts]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        for r in results:
            if isinstance(r, DiscoveredDevice):
                discovered.append(r)
        return discovered

    async def _ping_sweep(self, ips: list[str]) -> list[str]:
        """Find live hosts. Tries nmap first, falls back to asyncio ping."""
        try:
            return await self._nmap_ping_sweep(ips)
        except Exception:
            return await self._async_ping_sweep(ips)

    async def _nmap_ping_sweep(self, ips: list[str]) -> list[str]:
        """Use python-nmap to do a ping-only scan (no port scan)."""
        import nmap
        if self._nmap is None:
            self._nmap = nmap.PortScanner()
        # nmap -sn: ping sweep only (no port scan)
        ip_str = " ".join(ips)
        loop = asyncio.get_event_loop()
        # Run nmap in a thread (it's blocking)
        result = await loop.run_in_executor(
            None, lambda: self._nmap.scan(hosts=ip_str, arguments="-sn -T4")
        )
        live = list(result.all_hosts()) if hasattr(result, "all_hosts") else []
        return live

    async def _async_ping_sweep(self, ips: list[str]) -> list[str]:
        """Fallback: pure-Python ping sweep using ICMP socket.

        Works without nmap binary, but slower. Uses raw ICMP which requires
        root on Linux (or CAP_NET_RAW).
        """
        live: list[str] = []
        semaphore = asyncio.Semaphore(50)

        async def ping_one(ip: str) -> None:
            async with semaphore:
                if await self._ping(ip):
                    live.append(ip)

        await asyncio.gather(*[ping_one(ip) for ip in ips])
        return live

    async def _ping(self, ip: str, timeout: float = 1.0) -> bool:
        """Pure-Python ICMP ping. Returns True if host responds."""
        # Use TCP socket to port 80 (avoid needing raw socket permissions)
        # If port 80 closed but host is up, we get ECONNREFUSED → still "up"
        try:
            fut = asyncio.open_connection(ip, 80)
            reader, writer = await asyncio.wait_for(fut, timeout=timeout)
            writer.close()
            await writer.wait_closed()
            return True
        except (ConnectionRefusedError, asyncio.TimeoutError, OSError) as e:
            # ConnectionRefusedError means the host is up (TCP RST received)
            if isinstance(e, ConnectionRefusedError):
                return True
            return False

    async def _snmp_probe(self, ip: str, site_id: str = "") -> DiscoveredDevice:
        """Probe a single host with SNMP sysDescr GET. Returns DiscoveredDevice."""
        device = DiscoveredDevice(ip_address=ip)
        config = SNMPConfig(
            host=ip,
            community=self.snmp_community,
            timeout=self.snmp_timeout,
            retries=self.snmp_retries,
        )
        client = SNMPClient(config)
        try:
            poller = PollSysDescr()
            sysdesc = await poller.poll(client)
            device.sys_descr = sysdesc.sys_descr
            device.sys_object_id = sysdesc.sys_object_id
            device.hostname = sysdesc.sys_name if sysdesc.sys_name and sysdesc.sys_name != ip else None
            device.snmp_responds = True
            # Classify
            device_type, vendor = classify_by_sysdescr(sysdesc.sys_descr, sysdesc.sys_object_id)
            device.device_type = device_type
            device.vendor = vendor
        except Exception:
            # Host doesn't respond to SNMP (likely a server or non-SNMP IoT device)
            device.snmp_responds = False
            device.device_type = "server"  # default assumption for non-SNMP hosts
        # Try to discover MAC via ARP (best effort — only works for hosts on local subnet)
        device.mac_address = await self._arp_lookup(ip)
        if device.mac_address and device.vendor == "unknown":
            device.vendor = lookup_vendor_from_mac(device.mac_address)
        return device

    async def _arp_lookup(self, ip: str) -> str | None:
        """Best-effort ARP lookup for a local IP. Returns MAC or None.

        Reads /proc/net/arp on Linux (instant, no exec needed). Returns None
        for non-local IPs (different subnet).
        """
        try:
            with open("/proc/net/arp") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) >= 4 and parts[0] == ip:
                        mac = parts[3]
                        if mac != "00:00:00:00:00:00":
                            return mac
        except (FileNotFoundError, PermissionError):
            pass
        return None
