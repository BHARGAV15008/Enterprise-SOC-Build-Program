"""discovery.workers.topology_worker — Runs the discovery cycle every N minutes.

The cycle is:
  1. Scan configured subnets (nmap + SNMP probe)
  2. For each discovered device, poll LLDP/CDP/Bridge/ARP/BGP/OSPF MIBs
  3. Build the topology graph (NetworkX) from polling results
  4. Diff against the previous snapshot (ChangeDetector)
  5. Persist the new graph + record changes
  6. Repeat

For testing without real network devices, the worker can run in MOCK mode
where it generates synthetic devices and links.
"""
from __future__ import annotations

import asyncio
import os
import signal
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from ..snmp import SNMPClient, SNMPConfig
from ..snmp.pollers import (
    PollLLDP, PollCDP, PollBridgeTable, PollARPTable, PollBGP, PollOSPF,
    PollSysDescr, PollInterfaces,
)
from ..subnet_scanner import SubnetScanner, DiscoveredDevice
from ..topology.graph import TopologyGraph, DeviceNode, TopologyLink
from ..topology.change_detector import ChangeDetector, ChangeType, TopologyChange
from ..storage.storage import TopologyStorage


@dataclass
class TopologyWorker:
    """Periodic topology discovery + graph build worker.

    Usage:
        worker = TopologyWorker(
            storage_dsn="postgresql://soc:soc@timescaledb:5432/soc",
            subnets=["10.20.10.0/24", "10.30.40.0/24"],
            site_id="hq-datacenter",
            poll_interval_s=300,  # 5 minutes
        )
        await worker.start()
        # Run one cycle for testing
        await worker.run_once()
        await worker.stop()
    """
    storage_dsn: str = "postgresql://soc:soc@localhost:5432/soc"
    subnets: list[str] = field(default_factory=lambda: ["10.20.10.0/24"])
    site_id: str = "default"
    snmp_community: str = "public"
    poll_interval_s: int = 300              # 5 minutes
    mock_mode: bool = False                # when True, generates synthetic devices
    storage: TopologyStorage | None = None
    scanner: SubnetScanner | None = None
    change_detector: ChangeDetector = field(default_factory=ChangeDetector)
    _previous_graph: TopologyGraph | None = None
    _running: bool = False
    _task: asyncio.Task | None = None
    _last_cycle_at: float = 0.0
    _last_snapshot_id: int = 0
    _stats: dict[str, int] = field(default_factory=lambda: {
        "cycles_completed": 0,
        "devices_discovered": 0,
        "links_built": 0,
        "changes_detected": 0,
        "errors": 0,
    })

    async def start(self) -> None:
        """Initialize the worker."""
        self.storage = TopologyStorage(dsn=self.storage_dsn)
        await self.storage.start()
        # Apply migrations (idempotent)
        try:
            await self.storage.apply_migrations()
        except Exception as e:
            print(f"WARNING: migrations failed (likely already applied): {e}")
        # Load previous graph for change detection
        self._previous_graph = await self.storage.load_latest_graph()
        if not self.mock_mode:
            self.scanner = SubnetScanner(snmp_community=self.snmp_community)
        self._running = True

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        if self.storage is not None:
            await self.storage.stop()

    async def run(self) -> None:
        """Main loop: run discovery cycle every poll_interval_s."""
        await self.start()
        try:
            while self._running:
                try:
                    await self.run_once()
                except Exception as e:
                    self._stats["errors"] += 1
                    print(f"ERROR: topology worker cycle failed: {e}")
                await asyncio.sleep(self.poll_interval_s)
        finally:
            await self.stop()

    async def run_once(self) -> dict:
        """Run one discovery cycle. Returns stats dict."""
        cycle_start = time.monotonic()
        print(f"[topology-worker] starting cycle at {datetime.now(timezone.utc).isoformat()}")

        # Phase 1: discover devices (real or mock)
        if self.mock_mode:
            discovered_devices = self._mock_discover_devices()
        else:
            discovered_devices = await self._discover_devices()

        # Phase 2: poll each device for topology data
        if self.mock_mode:
            graph = self._mock_build_graph(discovered_devices)
        else:
            graph = await self._build_graph(discovered_devices)

        # Phase 3: detect changes
        changes = self.change_detector.diff(self._previous_graph, graph)
        for change in changes:
            try:
                if self.storage:
                    await self.storage.record_change(change)
            except Exception as e:
                print(f"WARNING: failed to record change: {e}")

        # Phase 4: persist
        snapshot_id = 0
        if self.storage:
            try:
                snapshot_id = await self.storage.upsert_graph(graph)
            except Exception as e:
                print(f"WARNING: failed to upsert graph: {e}")

        # Update stats
        self._previous_graph = graph
        self._last_snapshot_id = snapshot_id
        self._last_cycle_at = time.monotonic()
        self._stats["cycles_completed"] += 1
        self._stats["devices_discovered"] = graph.device_count()
        self._stats["links_built"] = graph.link_count()
        self._stats["changes_detected"] += len(changes)

        elapsed = time.monotonic() - cycle_start
        print(f"[topology-worker] cycle complete: {graph.device_count()} devices, "
              f"{graph.link_count()} links, {len(changes)} changes, "
              f"{elapsed:.1f}s elapsed, snapshot_id={snapshot_id}")
        return {
            "elapsed_seconds": elapsed,
            "devices": graph.device_count(),
            "links": graph.link_count(),
            "changes": len(changes),
            "snapshot_id": snapshot_id,
        }

    async def _discover_devices(self) -> list[DiscoveredDevice]:
        """Run subnet scanner against all configured subnets."""
        if self.scanner is None:
            return []
        all_devices: list[DiscoveredDevice] = []
        for cidr in self.subnets:
            devices = await self.scanner.scan_subnet(cidr, site_id=self.site_id)
            all_devices.extend(devices)
        return all_devices

    async def _build_graph(self, discovered_devices: list[DiscoveredDevice]) -> TopologyGraph:
        """Build a topology graph from discovered devices + SNMP polling results."""
        graph = TopologyGraph()
        # Add all devices as nodes
        for dev in discovered_devices:
            device_id = self._device_id(dev)
            node = DeviceNode(
                id=device_id,
                hostname=dev.hostname or dev.ip_address,
                ip_address=dev.ip_address,
                mac_address=dev.mac_address,
                device_type=dev.device_type,
                vendor=dev.vendor,
                site_id=self.site_id,
                snmp_responds=dev.snmp_responds,
                first_seen=dev.discovered_at,
                last_seen=dev.discovered_at,
            )
            # Add extra fields to the node data
            graph.add_device(node)
            # Add the sys_descr and sys_object_id to the node data
            if dev.sys_descr:
                graph._graph.nodes[device_id]["sys_descr"] = dev.sys_descr
            if dev.sys_object_id:
                graph._graph.nodes[device_id]["sys_object_id"] = dev.sys_object_id
        # For each SNMP-responding device, poll topology MIBs and add edges
        for dev in discovered_devices:
            if not dev.snmp_responds:
                continue
            device_id = self._device_id(dev)
            await self._poll_and_add_links(graph, device_id, dev.ip_address)
        return graph

    async def _poll_and_add_links(self, graph: TopologyGraph, device_id: str, ip: str) -> None:
        """Poll a device's MIBs and add topology links to the graph."""
        config = SNMPConfig(host=ip, community=self.snmp_community, timeout=2.0, retries=1)
        client = SNMPClient(config)

        # LLDP links (L2)
        try:
            lldp_remotes = await PollLLDP().poll(client)
            for rem in lldp_remotes:
                # Find the neighbor by chassis ID (often MAC) or sys_name (hostname)
                neighbor_id = self._find_neighbor_id(graph, rem.remote_chassis_id, rem.remote_sys_name)
                if neighbor_id:
                    graph.add_link(TopologyLink(
                        src_device_id=device_id,
                        dst_device_id=neighbor_id,
                        src_port=str(rem.local_port),
                        dst_port=rem.remote_port_desc,
                        link_type="L2",
                        protocol="LLDP",
                    ))
        except Exception as e:
            print(f"WARNING: LLDP poll failed for {ip}: {e}")

        # CDP links (L2 — Cisco fallback)
        try:
            cdp_remotes = await PollCDP().poll(client)
            for rem in cdp_remotes:
                neighbor_id = self._find_neighbor_id(graph, rem.remote_device_id, None)
                if neighbor_id:
                    graph.add_link(TopologyLink(
                        src_device_id=device_id,
                        dst_device_id=neighbor_id,
                        src_port=str(rem.local_port),
                        dst_port=rem.remote_port,
                        link_type="L2",
                        protocol="CDP",
                    ))
        except Exception:
            pass  # CDP not supported on this device

        # BGP peers (L3)
        try:
            bgp_peers = await PollBGP().poll(client)
            for peer in bgp_peers:
                neighbor_id = self._find_neighbor_by_ip(graph, peer.remote_addr)
                if neighbor_id:
                    graph.add_link(TopologyLink(
                        src_device_id=device_id,
                        dst_device_id=neighbor_id,
                        link_type="L3",
                        protocol="BGP",
                        state=peer.state,
                    ))
        except Exception:
            pass

        # OSPF neighbors (L3)
        try:
            ospf_nbrs = await PollOSPF().poll(client)
            for nbr in ospf_nbrs:
                neighbor_id = self._find_neighbor_by_ip(graph, nbr.neighbor_ip)
                if neighbor_id:
                    graph.add_link(TopologyLink(
                        src_device_id=device_id,
                        dst_device_id=neighbor_id,
                        link_type="L3",
                        protocol="OSPF",
                        state=nbr.state,
                    ))
        except Exception:
            pass

    def _find_neighbor_id(self, graph: TopologyGraph, chassis_or_device_id: str | None,
                          sys_name: str | None) -> str | None:
        """Find a device in the graph by chassis ID (MAC), hostname, or device ID."""
        if not chassis_or_device_id and not sys_name:
            return None
        # Normalize: chassis_id might be MAC format
        for node_id, data in graph._graph.nodes(data=True):
            if chassis_or_device_id:
                if data.get("mac_address") and chassis_or_device_id.lower() in data["mac_address"].lower():
                    return node_id
                if chassis_or_device_id.lower() in node_id.lower():
                    return node_id
            if sys_name:
                if data.get("hostname") and sys_name.lower() in data["hostname"].lower():
                    return node_id
        return None

    def _find_neighbor_by_ip(self, graph: TopologyGraph, ip: str) -> str | None:
        """Find a device in the graph by IP address."""
        for node_id, data in graph._graph.nodes(data=True):
            if data.get("ip_address") == ip:
                return node_id
        return None

    def _device_id(self, dev: DiscoveredDevice) -> str:
        """Generate a stable device ID from MAC or hostname or IP."""
        if dev.mac_address:
            return f"dev-{dev.mac_address.replace(':', '').lower()}"
        if dev.hostname:
            return f"dev-{dev.hostname.lower()}"
        return f"dev-{dev.ip_address.replace('.', '-')}"

    # ─── MOCK MODE (for testing without real network devices) ────────────────

    def _mock_discover_devices(self) -> list[DiscoveredDevice]:
        """Generate synthetic devices for testing."""
        mock_data = [
            ("core-router-01", "10.20.10.1", "00:1B:44:11:3A:B7", "router", "cisco"),
            ("core-switch-01", "10.20.10.2", "00:1B:44:11:3A:B8", "switch", "cisco"),
            ("core-switch-02", "10.20.10.3", "00:1B:44:11:3A:B9", "switch", "cisco"),
            ("edge-firewall-01", "10.20.10.4", "00:1B:44:11:3A:BA", "firewall", "fortinet"),
            ("app-server-01", "10.20.10.10", "00:50:56:A1:2B:3C", "server", "vmware"),
            ("app-server-02", "10.20.10.11", "00:50:56:A1:2B:3D", "server", "vmware"),
            ("db-server-01", "10.20.10.20", "00:50:56:A1:2B:4E", "server", "vmware"),
        ]
        now = datetime.now(timezone.utc).isoformat()
        return [
            DiscoveredDevice(
                ip_address=ip, mac_address=mac, hostname=hostname,
                device_type=dt, vendor=vendor,
                sys_descr=f"{vendor} {dt} device", sys_object_id="1.3.6.1.4.1.9",
                snmp_responds=True, discovered_at=now,
            )
            for hostname, ip, mac, dt, vendor in mock_data
        ]

    def _mock_build_graph(self, discovered: list[DiscoveredDevice]) -> TopologyGraph:
        """Build a graph with mock topology links."""
        graph = TopologyGraph()
        # Add all devices as nodes
        for dev in discovered:
            device_id = self._device_id(dev)
            node = DeviceNode(
                id=device_id,
                hostname=dev.hostname or dev.ip_address,
                ip_address=dev.ip_address,
                mac_address=dev.mac_address,
                device_type=dev.device_type,
                vendor=dev.vendor,
                site_id=self.site_id,
                snmp_responds=dev.snmp_responds,
                first_seen=dev.discovered_at,
                last_seen=dev.discovered_at,
            )
            graph.add_device(node)

        # Add mock L2 links (LLDP-style)
        # core-router-01 ↔ core-switch-01 ↔ app-server-01
        # core-router-01 ↔ core-switch-02 ↔ app-server-02 ↔ db-server-01
        # core-switch-01 ↔ core-switch-02 (inter-switch link)
        # core-router-01 ↔ edge-firewall-01 (upstream)
        mock_links = [
            ("dev-001b44113ab7", "dev-001b44113ab8", "LLDP", "Gi0/0/1", "Gi1/0/24"),  # router ↔ sw1
            ("dev-001b44113ab7", "dev-001b44113ab9", "LLDP", "Gi0/0/2", "Gi1/0/24"),  # router ↔ sw2
            ("dev-001b44113ab8", "dev-005056a12b3c", "LLDP", "Gi1/0/1", "eth0"),      # sw1 ↔ app1
            ("dev-001b44113ab9", "dev-005056a12b3d", "LLDP", "Gi1/0/1", "eth0"),      # sw2 ↔ app2
            ("dev-005056a12b3d", "dev-005056a12b4e", "LLDP", "eth1",  "eth0"),         # app2 ↔ db1
            ("dev-001b44113ab8", "dev-001b44113ab9", "LLDP", "Gi1/0/48", "Gi1/0/48"), # sw1 ↔ sw2
            ("dev-001b44113ab7", "dev-001b44113aba", "BGP",   None,     None),         # router ↔ firewall
        ]
        for src, dst, protocol, src_port, dst_port in mock_links:
            graph.add_link(TopologyLink(
                src_device_id=src, dst_device_id=dst,
                src_port=src_port, dst_port=dst_port,
                link_type="L3" if protocol == "BGP" else "L2",
                protocol=protocol,
                state="up",
            ))
        return graph

    def status(self) -> dict:
        return {
            "running": self._running,
            "mock_mode": self.mock_mode,
            "site_id": self.site_id,
            "subnets": self.subnets,
            "poll_interval_s": self.poll_interval_s,
            "last_cycle_at": self._last_cycle_at,
            "last_snapshot_id": self._last_snapshot_id,
            "previous_graph_device_count": self._previous_graph.device_count() if self._previous_graph else 0,
            "stats": self._stats,
        }


async def main() -> None:
    """Run the topology worker. For Docker / direct execution."""
    worker = TopologyWorker(
        storage_dsn=os.environ.get("TIMESCALE_DSN", "postgresql://soc:soc-dev-password@timescaledb:5432/soc"),
        subnets=os.environ.get("DISCOVERY_SUBNETS", "10.20.10.0/24").split(","),
        site_id=os.environ.get("SITE_ID", "default"),
        snmp_community=os.environ.get("SNMP_COMMUNITY", "public"),
        poll_interval_s=int(os.environ.get("POLL_INTERVAL_S", "300")),
        mock_mode=os.environ.get("MOCK_MODE", "true").lower() == "true",  # default mock for safety
    )

    # Handle graceful shutdown
    loop = asyncio.get_event_loop()
    stop_event = asyncio.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop_event.set)

    worker_task = asyncio.create_task(worker.run())
    await stop_event.wait()

    print("\n[topology-worker] shutting down...")
    await worker.stop()
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass
    print("[topology-worker] shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())
