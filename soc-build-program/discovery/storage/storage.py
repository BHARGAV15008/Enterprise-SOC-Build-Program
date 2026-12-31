"""discovery.storage.storage — Topology persistence layer.

Wraps the existing Phase 1 PostgresPool with topology-specific queries.
Reuses the same TimescaleDB instance + same database as Phase 1 metrics/flows.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from ingestion.resilience.connection_pool import PostgresPool
from ..topology.graph import TopologyGraph, DeviceNode, TopologyLink
from ..topology.change_detector import TopologyChange


class TopologyStorage:
    """TimescaleDB storage for topology graph + changes.

    Usage:
        storage = TopologyStorage(dsn="postgresql://soc:soc@timescaledb:5432/soc")
        await storage.start()
        await storage.apply_migrations()
        # Upsert devices + links from current graph
        await storage.upsert_graph(graph, snapshot_id=123)
        # Record a topology change
        await storage.record_change(change)
        # Query the latest graph
        graph = await storage.load_latest_graph()
        await storage.stop()
    """

    def __init__(self, dsn: str = "postgresql://soc:soc@localhost:5432/soc"):
        self._pool = PostgresPool(dsn=dsn, min_size=3, max_size=20, command_timeout=30.0)

    async def start(self) -> None:
        await self._pool.start()

    async def stop(self) -> None:
        await self._pool.stop()

    async def health(self) -> bool:
        try:
            return await self._pool.fetchval("SELECT 1") == 1
        except Exception:
            return False

    async def apply_migrations(self) -> list[str]:
        """Apply Phase 2 SQL migrations (004_create_topology_tables.sql)."""
        from pathlib import Path
        mdir = Path(__file__).parent / "migrations"
        applied: list[str] = []
        for sql_file in sorted(mdir.glob("*.sql")):
            sql = sql_file.read_text()
            try:
                await self._pool.execute(sql)
                applied.append(sql_file.name)
            except Exception as e:
                raise RuntimeError(f"Migration {sql_file.name} failed: {e}") from e
        return applied

    async def upsert_device(self, device: DeviceNode) -> None:
        """Insert or update a device."""
        await self._pool.execute(
            """
            INSERT INTO devices (id, hostname, ip_address, mac_address, device_type,
                                  vendor, model, site_id, snmp_responds, sys_descr,
                                  sys_object_id, first_seen, last_seen)
            VALUES ($1, $2, $3::inet, $4::macaddr, $5, $6, $7, $8, $9, $10, $11, NOW(), NOW())
            ON CONFLICT (id) DO UPDATE SET
                hostname = EXCLUDED.hostname,
                ip_address = EXCLUDED.ip_address,
                mac_address = EXCLUDED.mac_address,
                device_type = EXCLUDED.device_type,
                vendor = EXCLUDED.vendor,
                model = EXCLUDED.model,
                site_id = EXCLUDED.site_id,
                snmp_responds = EXCLUDED.snmp_responds,
                sys_descr = EXCLUDED.sys_descr,
                sys_object_id = EXCLUDED.sys_object_id,
                last_seen = NOW()
            """,
            device.id, device.hostname, device.ip_address,
            device.mac_address, device.device_type, device.vendor,
            device.model, device.site_id, device.snmp_responds,
            device.sys_descr if hasattr(device, "sys_descr") else None,
            device.sys_object_id if hasattr(device, "sys_object_id") else None,
        )

    async def upsert_link(self, link: TopologyLink) -> None:
        """Insert or update a topology link."""
        await self._pool.execute(
            """
            INSERT INTO topology_links (src_device_id, dst_device_id, src_port, dst_port,
                                          link_type, protocol, metric, state, last_seen)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, NOW())
            ON CONFLICT (src_device_id, dst_device_id, src_port, dst_port, protocol)
            DO UPDATE SET
                state = EXCLUDED.state,
                metric = EXCLUDED.metric,
                last_seen = NOW()
            """,
            link.src_device_id, link.dst_device_id, link.src_port, link.dst_port,
            link.link_type, link.protocol, link.metric, link.state,
        )

    async def upsert_graph(self, graph: TopologyGraph, snapshot_id: int | None = None) -> int:
        """Upsert all devices + links from a TopologyGraph. Returns snapshot ID."""
        # Upsert devices
        for node_id, data in graph._graph.nodes(data=True):
            try:
                device = DeviceNode(**{k: v for k, v in data.items() if k in DeviceNode.__dataclass_fields__})
                await self.upsert_device(device)
            except Exception:
                continue
        # Upsert links
        for u, v, k, data in graph._graph.edges(keys=True, data=True):
            try:
                link = TopologyLink(**{k_: v for k_, v in data.items() if k_ in TopologyLink.__dataclass_fields__})
                await self.upsert_link(link)
            except Exception:
                continue
        # Save snapshot
        graph_dict = graph.to_dict()
        snapshot_row = await self._pool.fetchrow(
            """
            INSERT INTO topology_snapshots (taken_at, device_count, link_count, graph_hash, graph_json)
            VALUES (NOW(), $1, $2, $3, $4::jsonb)
            RETURNING snapshot_id
            """,
            graph_dict["device_count"], graph_dict["link_count"],
            graph_dict["hash"], json.dumps(graph_dict, default=str),
        )
        return snapshot_row["snapshot_id"] if snapshot_row else 0

    async def record_change(self, change: TopologyChange) -> None:
        """Record a topology change."""
        await self._pool.execute(
            """
            INSERT INTO topology_changes (time, change_type, device_id, link_signature, severity, details, detected_at)
            VALUES (NOW(), $1, $2, $3, $4, $5::jsonb, NOW())
            """,
            change.change_type.value if hasattr(change.change_type, "value") else str(change.change_type),
            change.device_id,
            change.link_signature,
            change.severity,
            json.dumps(change.details or {}, default=str),
        )

    async def load_latest_graph(self) -> TopologyGraph | None:
        """Load the most recent topology snapshot."""
        row = await self._pool.fetchrow(
            "SELECT graph_json FROM topology_snapshots ORDER BY taken_at DESC LIMIT 1"
        )
        if not row:
            return None
        try:
            data = json.loads(row["graph_json"]) if isinstance(row["graph_json"], str) else row["graph_json"]
            return TopologyGraph.from_dict(data)
        except Exception:
            return None

    async def get_device(self, device_id: str) -> dict | None:
        """Fetch a single device by ID."""
        row = await self._pool.fetchrow(
            "SELECT * FROM devices WHERE id = $1", device_id
        )
        return dict(row) if row else None

    async def list_devices(
        self, site_id: str | None = None, device_type: str | None = None, limit: int = 1000
    ) -> list[dict]:
        """List devices with optional filters."""
        conditions = []
        params: list[Any] = []
        if site_id:
            conditions.append(f"site_id = ${len(params) + 1}")
            params.append(site_id)
        if device_type:
            conditions.append(f"device_type = ${len(params) + 1}")
            params.append(device_type)
        where = " AND ".join(conditions) if conditions else "TRUE"
        params.append(limit)
        rows = await self._pool.fetch(
            f"SELECT * FROM devices WHERE {where} ORDER BY last_seen DESC LIMIT ${len(params)}",
            *params
        )
        return [dict(r) for r in rows]

    async def list_changes(
        self, since: str | None = None, change_type: str | None = None,
        severity: str | None = None, limit: int = 100
    ) -> list[dict]:
        """List topology changes with optional filters."""
        conditions = []
        params: list[Any] = []
        if since:
            conditions.append(f"time >= ${len(params) + 1}::timestamptz")
            params.append(since)
        if change_type:
            conditions.append(f"change_type = ${len(params) + 1}")
            params.append(change_type)
        if severity:
            conditions.append(f"severity = ${len(params) + 1}")
            params.append(severity)
        where = " AND ".join(conditions) if conditions else "TRUE"
        params.append(limit)
        rows = await self._pool.fetch(
            f"SELECT * FROM topology_changes WHERE {where} ORDER BY time DESC LIMIT ${len(params)}",
            *params
        )
        return [dict(r) for r in rows]

    async def list_snapshots(self, limit: int = 50) -> list[dict]:
        """List historical topology snapshots (metadata only)."""
        rows = await self._pool.fetch(
            """SELECT snapshot_id, taken_at, device_count, link_count, graph_hash
               FROM topology_snapshots
               ORDER BY taken_at DESC LIMIT $1""",
            limit
        )
        return [dict(r) for r in rows]

    async def get_snapshot(self, snapshot_id: int) -> dict | None:
        """Get a specific snapshot including the graph JSON."""
        row = await self._pool.fetchrow(
            "SELECT * FROM topology_snapshots WHERE snapshot_id = $1",
            snapshot_id
        )
        return dict(row) if row else None
