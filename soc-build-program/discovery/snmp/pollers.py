"""discovery.snmp.pollers — Per-MIB poller functions.

Each poller wraps an SNMPClient.walk() call, parses the raw OID responses into
typed Python dicts, and returns structured topology data.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from . import mibs
from .client import SNMPClient, SNMPConfig


# ─── LLDP (L2 topology: standard) ──────────────────────────────────────────

@dataclass
class LLDPRemote:
    local_port: int                 # local port index
    remote_chassis_id: str          # neighbor chassis ID (often MAC)
    remote_port_id: str             # neighbor port ID
    remote_port_desc: str | None    # neighbor port description (e.g., "GigabitEthernet0/1")
    remote_sys_name: str | None     # neighbor hostname
    remote_sys_desc: str | None     # neighbor sysDescr


class PollLLDP:
    """Poll LLDP-MIB::lldpRemTable for LLDP neighbor information.

    Returns one LLDPRemote per (local_port, neighbor) pair.
    """

    async def poll(self, client: SNMPClient) -> list[LLDPRemote]:
        # Walk the lldpRemTable subtree
        rows = await client.walk(mibs.LLDP_REM_TABLE, max_repetitions=50)
        # Each row is (oid, value) where oid is like:
        # 1.0.8802.1.1.2.1.4.1.1.<col>.<timeMark>.<localPort>.<remIndex>
        remotes: list[LLDPRemote] = []
        # Build a dict keyed by (localPort, remIndex)
        by_pair: dict[tuple[int, int], dict[int, str]] = {}
        for oid, val in rows:
            parts = oid.split(".")
            # Skip the table prefix, find col + indexes
            # OID pattern: 1.0.8802.1.1.2.1.4.1.1.<col>.<timeMark>.<localPort>.<remIndex>
            try:
                idx = oid.index("1.0.8802.1.1.2.1.4.1.1.")
                tail = oid[idx + len("1.0.8802.1.1.2.1.4.1.1."):]
                parts = tail.split(".")
                if len(parts) < 4:
                    continue
                col = int(parts[0])
                time_mark = int(parts[1])
                local_port = int(parts[2])
                rem_idx = int(parts[3])
                key = (local_port, rem_idx)
                by_pair.setdefault(key, {})[col] = val
            except (ValueError, IndexError):
                continue
        # Convert to LLDPRemote
        # Column numbers per LLDP-MIB: 5=chassisId, 7=portId, 8=portDesc, 9=sysName, 10=sysDesc
        for (local_port, rem_idx), cols in by_pair.items():
            remotes.append(LLDPRemote(
                local_port=local_port,
                remote_chassis_id=cols.get(5, ""),
                remote_port_id=cols.get(7, ""),
                remote_port_desc=cols.get(8),
                remote_sys_name=cols.get(9),
                remote_sys_desc=cols.get(10),
            ))
        return remotes


# ─── CDP (L2 topology: Cisco-proprietary fallback) ──────────────────────────

@dataclass
class CDPRemote:
    local_port: int                 # ifIndex of local interface
    remote_device_id: str           # neighbor device ID (often hostname)
    remote_port: str                # neighbor interface
    remote_platform: str | None
    remote_address: str | None      # IP address


class PollCDP:
    """Poll CISCO-CDP-MIB::cdpCacheTable for Cisco CDP neighbor info."""

    async def poll(self, client: SNMPClient) -> list[CDPRemote]:
        rows = await client.walk(mibs.CDP_CACHE_TABLE, max_repetitions=50)
        remotes: list[CDPRemote] = []
        by_pair: dict[tuple[int, int], dict[int, str]] = {}
        for oid, val in rows:
            # OID: 1.3.6.1.4.1.9.9.23.1.2.1.1.<col>.<ifIndex>.<cdpCacheEntryIndex>
            try:
                idx = oid.index("1.3.6.1.4.1.9.9.23.1.2.1.1.")
                tail = oid[idx + len("1.3.6.1.4.1.9.9.23.1.2.1.1."):]
                parts = tail.split(".")
                if len(parts) < 3:
                    continue
                col = int(parts[0])
                if_idx = int(parts[1])
                entry_idx = int(parts[2])
                key = (if_idx, entry_idx)
                by_pair.setdefault(key, {})[col] = val
            except (ValueError, IndexError):
                continue
        # Column numbers per CISCO-CDP-MIB:
        # 4=cdpCacheAddress, 6=cdpCacheDeviceId, 7=cdpCacheDevicePort, 8=cdpCachePlatform
        for (if_idx, _), cols in by_pair.items():
            remotes.append(CDPRemote(
                local_port=if_idx,
                remote_device_id=cols.get(6, ""),
                remote_port=cols.get(7, ""),
                remote_platform=cols.get(8),
                remote_address=cols.get(4),
            ))
        return remotes


# ─── Bridge table (MAC → port mapping) ─────────────────────────────────────

@dataclass
class BridgeFdbEntry:
    mac_address: str
    bridge_port: int                # dot1dTpFdbPort
    status: str                     # learned | invalid | self | mgmt


class PollBridgeTable:
    """Poll BRIDGE-MIB::dot1dTpFdbTable (MAC forwarding database).

    Returns one BridgeFdbEntry per learned MAC.
    Also polls dot1dBasePortIfIndex to map bridge_port → ifIndex.
    """

    async def poll(self, client: SNMPClient) -> list[BridgeFdbEntry]:
        rows = await client.walk(mibs.DOT1D_TP_FDB_PORT, max_repetitions=50)
        entries: list[BridgeFdbEntry] = []
        status_rows = await client.walk(mibs.DOT1D_TP_FDB_STATUS, max_repetitions=50)
        status_map: dict[str, str] = {}
        # Status OID: 1.3.6.1.2.1.17.4.3.1.3.<mac-encoded>
        for oid, val in status_rows:
            status_map[oid] = val
        for oid, val in rows:
            # OID: 1.3.6.1.2.1.17.4.3.1.2.<mac-as-dotted-decimal>
            mac_parts = oid.split(".")[-6:]
            if len(mac_parts) < 6:
                continue
            try:
                mac = ":".join(f"{int(p):02x}" for p in mac_parts)
            except ValueError:
                continue
            status_code = status_map.get(oid.replace("1.2.", "1.3.", 1).rsplit(".", 1)[0] + ".1.3." + ".".join(mac_parts), "")
            entries.append(BridgeFdbEntry(
                mac_address=mac,
                bridge_port=int(val) if val.isdigit() else 0,
                status=_decode_fdb_status(val),
            ))
        return entries


def _decode_fdb_status(val: Any) -> str:
    if isinstance(val, str) and val.isdigit():
        code = int(val)
    elif isinstance(val, int):
        code = val
    else:
        return "unknown"
    return {1: "other", 2: "invalid", 3: "learned", 4: "self", 5: "mgmt"}.get(code, "unknown")


# ─── ARP table (IP → MAC mapping) ──────────────────────────────────────────

@dataclass
class ARPEntry:
    ip_address: str
    mac_address: str
    interface: str | None = None


class PollARPTable:
    """Poll IP-MIB::ipNetToPhysicalTable (modern) or ipNetToMediaTable (legacy).

    Returns one ARPEntry per IP→MAC mapping.
    """

    async def poll(self, client: SNMPClient) -> list[ARPEntry]:
        # Try modern RFC 4293 first
        try:
            rows = await client.walk(mibs.IP_NET_TO_PHYSICAL_PHYS_ADDRESS, max_repetitions=50)
            if rows:
                return self._parse_modern(rows)
        except Exception:
            pass
        # Fallback to legacy RFC 2011
        rows = await client.walk(mibs.IP_NET_TO_MEDIA_PHYS_ADDRESS, max_repetitions=50)
        return self._parse_legacy(rows)

    def _parse_modern(self, rows: list[tuple[str, Any]]) -> list[ARPEntry]:
        # OID: 1.3.6.1.2.1.4.35.1.4.<zone>.<ifIndex>.<ip-version>.<ip-encoded>
        entries: list[ARPEntry] = []
        for oid, val in rows:
            parts = oid.split(".")
            if len(parts) < 7:
                continue
            # Extract the IP (last 4 octets for IPv4)
            ip_parts = parts[-4:]
            try:
                ip = ".".join(str(int(p)) for p in ip_parts)
            except ValueError:
                continue
            mac = _decode_mac(val)
            entries.append(ARPEntry(ip_address=ip, mac_address=mac))
        return entries

    def _parse_legacy(self, rows: list[tuple[str, Any]]) -> list[ARPEntry]:
        # OID: 1.3.6.1.2.1.4.22.1.2.<ifIndex>.<ip-encoded>
        entries: list[ARPEntry] = []
        for oid, val in rows:
            parts = oid.split(".")
            if len(parts) < 6:
                continue
            ip_parts = parts[-4:]
            try:
                ip = ".".join(str(int(p)) for p in ip_parts)
            except ValueError:
                continue
            mac = _decode_mac(val)
            entries.append(ARPEntry(ip_address=ip, mac_address=mac))
        return entries


def _decode_mac(val: Any) -> str:
    """Decode an SNMP MAC value into aa:bb:cc:dd:ee:ff format."""
    if isinstance(val, str):
        # PySNMP returns MACs as hex string like "aa bb cc dd ee ff"
        if all(c in "0123456789abcdefABCDEF " for c in val):
            parts = val.split()
            if len(parts) == 6:
                return ":".join(parts).lower()
        return val
    return str(val)


# ─── BGP peers (L3 topology) ───────────────────────────────────────────────

@dataclass
class BGPPeer:
    remote_addr: str
    remote_as: int
    state: str                    # idle | connect | active | opensent | openconfirm | established


class PollBGP:
    """Poll BGP4-MIB::bgpPeerTable."""

    async def poll(self, client: SNMPClient) -> list[BGPPeer]:
        rows = await client.walk(mibs.BGP_PEER_REMOTE_AS, max_repetitions=50)
        peers: list[BGPPeer] = []
        for oid, val in rows:
            # OID: 1.3.6.1.2.1.15.3.1.9.<remoteIP>
            parts = oid.split(".")
            ip_parts = parts[-4:]
            try:
                remote_addr = ".".join(str(int(p)) for p in ip_parts)
                remote_as = int(val) if val.isdigit() else 0
            except ValueError:
                continue
            peers.append(BGPPeer(
                remote_addr=remote_addr,
                remote_as=remote_as,
                state="established",  # will be filled by state walk
            ))
        # Walk state to populate
        state_rows = await client.walk(mibs.BGP_PEER_STATE, max_repetitions=50)
        state_map: dict[str, str] = {}
        for oid, val in state_rows:
            parts = oid.split(".")
            ip_parts = parts[-4:]
            remote_addr = ".".join(str(int(p)) for p in ip_parts)
            state_map[remote_addr] = val
        for peer in peers:
            state_code = state_map.get(peer.remote_addr, "1")
            try:
                code = int(state_code)
                peer.state = {1: "idle", 2: "connect", 3: "active", 4: "opensent", 5: "openconfirm", 6: "established"}.get(code, "unknown")
            except (ValueError, TypeError):
                peer.state = "unknown"
        return peers


# ─── OSPF neighbors (L3 topology) ──────────────────────────────────────────

@dataclass
class OSPFNeighbor:
    router_id: str
    neighbor_ip: str
    state: str                    # down | attempt | init | twoWay | exchangeStart | exchange | loading | full


class PollOSPF:
    """Poll OSPF-MIB::ospfNbrTable."""

    async def poll(self, client: SNMPClient) -> list[OSPFNeighbor]:
        rows = await client.walk(mibs.OSPF_NBR_ROUTER_ID, max_repetitions=50)
        neighbors: list[OSPFNeighbor] = []
        for oid, val in rows:
            # OID: 1.3.6.1.2.1.14.10.1.1.3.<areaId>.<neighborIP>
            parts = oid.split(".")
            # The last 4 parts are the neighbor IP
            ip_parts = parts[-4:]
            try:
                neighbor_ip = ".".join(str(int(p)) for p in ip_parts)
                router_id = val
            except ValueError:
                continue
            neighbors.append(OSPFNeighbor(
                router_id=router_id,
                neighbor_ip=neighbor_ip,
                state="full",
            ))
        # Walk state
        state_rows = await client.walk(mibs.OSPF_NBR_STATE, max_repetitions=50)
        state_map: dict[str, str] = {}
        for oid, val in state_rows:
            parts = oid.split(".")
            ip_parts = parts[-4:]
            neighbor_ip = ".".join(str(int(p)) for p in ip_parts)
            state_map[neighbor_ip] = val
        for nbr in neighbors:
            state_code = state_map.get(nbr.neighbor_ip, "8")
            try:
                code = int(state_code)
                nbr.state = {1: "down", 2: "attempt", 3: "init", 4: "twoWay",
                             5: "exchangeStart", 6: "exchange", 7: "loading", 8: "full"}.get(code, "unknown")
            except (ValueError, TypeError):
                nbr.state = "unknown"
        return neighbors


# ─── sysDescr + sysObjectID (device identification) ────────────────────────

@dataclass
class SysDesc:
    sys_descr: str
    sys_object_id: str
    sys_name: str
    sys_uptime: str
    sys_location: str
    sys_contact: str


class PollSysDescr:
    """Poll SNMPv2-MIB sysDescr, sysObjectID, sysName, etc."""

    async def poll(self, client: SNMPClient) -> SysDesc:
        sys_descr = await client.get(mibs.SYS_DESCR)
        sys_object_id = await client.get(mibs.SYS_OBJECT_ID)
        sys_name = await client.get(mibs.SYS_NAME)
        sys_uptime = await client.get(mibs.SYS_UPTIME)
        sys_location = await client.get(mibs.SYS_LOCATION)
        sys_contact = await client.get(mibs.SYS_CONTACT)
        return SysDesc(
            sys_descr=sys_descr or "",
            sys_object_id=sys_object_id or "",
            sys_name=sys_name or "",
            sys_uptime=sys_uptime or "",
            sys_location=sys_location or "",
            sys_contact=sys_contact or "",
        )


# ─── Interface table (for port names + status) ────────────────────────────

@dataclass
class Interface:
    if_index: int
    name: str                      # ifDescr (e.g., "GigabitEthernet0/1")
    type: str                      # ethernetCsmacd, softwareLoopback, etc.
    mtu: int
    speed: int                     # bits per second
    mac_address: str | None
    admin_status: str              # up | down | testing
    oper_status: str               # up | down | testing | unknown
    alias: str | None              # ifAlias (description)


class PollInterfaces:
    """Poll IF-MIB::ifTable."""

    async def poll(self, client: SNMPClient) -> list[Interface]:
        # Walk ifDescr to get all interface indexes
        descr_rows = await client.walk(mibs.IF_DESCR, max_repetitions=50)
        if_map: dict[int, dict[str, Any]] = {}
        for oid, val in descr_rows:
            parts = oid.split(".")
            try:
                if_index = int(parts[-1])
            except (ValueError, IndexError):
                continue
            if_map.setdefault(if_index, {})["name"] = val

        # Walk ifOperStatus, ifAdminStatus, ifSpeed, ifAlias, ifPhysAddress
        for col, key in [(mibs.IF_OPER_STATUS, "oper_status"),
                         (mibs.IF_ADMIN_STATUS, "admin_status"),
                         (mibs.IF_SPEED, "speed"),
                         (mibs.IF_ALIAS, "alias"),
                         (mibs.IF_PHYS_ADDRESS, "mac_address"),
                         (mibs.IF_TYPE, "type"),
                         (mibs.IF_MTU, "mtu")]:
            try:
                rows = await client.walk(col, max_repetitions=50)
                for oid, val in rows:
                    parts = oid.split(".")
                    try:
                        if_index = int(parts[-1])
                    except (ValueError, IndexError):
                        continue
                    if_map.setdefault(if_index, {})[key] = val
            except Exception:
                continue

        interfaces: list[Interface] = []
        for if_index, fields in if_map.items():
            interfaces.append(Interface(
                if_index=if_index,
                name=fields.get("name", ""),
                type=fields.get("type", ""),
                mtu=int(fields.get("mtu", "1500") or 0) if str(fields.get("mtu", "")).isdigit() else 0,
                speed=int(fields.get("speed", "0") or 0) if str(fields.get("speed", "")).isdigit() else 0,
                mac_address=fields.get("mac_address"),
                admin_status=_decode_if_status(fields.get("admin_status", "")),
                oper_status=_decode_if_status(fields.get("oper_status", "")),
                alias=fields.get("alias"),
            ))
        return interfaces


def _decode_if_status(val: Any) -> str:
    if isinstance(val, str) and val.isdigit():
        code = int(val)
        return {1: "up", 2: "down", 3: "testing", 4: "unknown"}.get(code, "unknown")
    if isinstance(val, int):
        return {1: "up", 2: "down", 3: "testing", 4: "unknown"}.get(val, "unknown")
    return "unknown"
