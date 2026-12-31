"""
ingestion/storage/timescale.py — TimescaleDB storage layer.

Wraps asyncpg + PostgresPool with metric/flow-specific queries.
All batch writes go through COPY FROM STDIN (50-100x faster than INSERT).
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from typing import Any

from ..resilience.connection_pool import PostgresPool


class TimescaleStorage:
    """TimescaleDB storage layer for network metrics + flow records.

    Usage:
        storage = TimescaleStorage(dsn="postgresql://soc:soc@timescaledb:5432/soc")
        await storage.start()
        await storage.write_metrics([
            {"time": "2026-11-18T10:00:00Z", "device_id": "sw1", "site_id": "hq",
             "metric_name": "interface.eth0.in.bytes", "metric_type": "counter",
             "value": 12345678, "labels": {"ifIndex": 1}},
        ])
        rows = await storage.query_metrics(
            device_id="sw1", metric_name="interface.eth0.in.bytes",
            start="2026-11-18T00:00:00Z", end="2026-11-18T12:00:00Z", rollup="5m"
        )
        await storage.stop()
    """

    def __init__(self, dsn: str = "postgresql://soc:soc@localhost:5432/soc"):
        self._pool = PostgresPool(dsn=dsn, min_size=5, max_size=50, command_timeout=30.0)

    async def start(self) -> None:
        await self._pool.start()

    async def stop(self) -> None:
        await self._pool.stop()

    async def health(self) -> bool:
        try:
            val = await self._pool.fetchval("SELECT 1")
            return val == 1
        except Exception:
            return False

    async def apply_migrations(self, migrations_dir: str = None) -> list[str]:
        """Apply SQL migrations in order. Idempotent (uses IF NOT EXISTS)."""
        from pathlib import Path
        mdir = Path(migrations_dir) if migrations_dir else Path(__file__).parent / "migrations"
        applied: list[str] = []
        for sql_file in sorted(mdir.glob("*.sql")):
            sql = sql_file.read_text()
            try:
                await self._pool.execute(sql)
                applied.append(sql_file.name)
            except Exception as e:
                # Re-raise with file context for debugging
                raise RuntimeError(f"Migration {sql_file.name} failed: {e}") from e
        return applied

    async def write_metrics(self, metrics: list[dict[str, Any]]) -> int:
        """Bulk-write metric rows via COPY FROM STDIN.

        Each metric dict must have:
          time (ISO 8601 string), device_id, site_id, metric_name,
          metric_type ('gauge'|'counter'|'rate'), value (float), labels (dict)
        """
        if not metrics:
            return 0
        columns = ["time", "device_id", "site_id", "metric_name", "metric_type", "value", "labels"]
        records: list[tuple] = []
        for m in metrics:
            records.append((
                m["time"],
                m["device_id"],
                m["site_id"],
                m["metric_name"],
                m["metric_type"],
                float(m["value"]),
                json.dumps(m.get("labels", {})),
            ))
        await self._pool.copy_records_to_table("network_metrics", columns, records)
        return len(records)

    async def write_flows(self, flows: list[dict[str, Any]]) -> int:
        """Bulk-write flow records via COPY FROM STDIN."""
        if not flows:
            return 0
        columns = ["time", "src_ip", "dst_ip", "src_port", "dst_port", "protocol",
                   "bytes", "packets", "src_asn", "dst_asn", "application",
                   "direction", "device_id", "site_id"]
        records: list[tuple] = []
        for f in flows:
            records.append((
                f["time"],
                f["src_ip"], f["dst_ip"],
                f.get("src_port"), f.get("dst_port"),
                f.get("protocol"),
                int(f["bytes"]), int(f["packets"]),
                f.get("src_asn"), f.get("dst_asn"),
                f.get("application"),
                f["direction"],
                f["device_id"], f["site_id"],
            ))
        await self._pool.copy_records_to_table("flow_records", columns, records)
        return len(records)

    async def query_metrics(
        self,
        device_id: str | None = None,
        metric_name: str | None = None,
        site_id: str | None = None,
        start: str | None = None,
        end: str | None = None,
        rollup: str | None = None,    # None=raw, '5m', '1h'
        limit: int = 1000,
    ) -> list[dict[str, Any]]:
        """Query metrics with optional rollup. Returns list of dicts."""
        if rollup == "5m":
            table = "metrics_5m"
            time_col = "bucket"
            value_col = "avg_value"
        elif rollup == "1h":
            table = "metrics_1h"
            time_col = "bucket"
            value_col = "avg_value"
        else:
            table = "network_metrics"
            time_col = "time"
            value_col = "value"

        conditions = []
        params: list[Any] = []
        if device_id:
            conditions.append("device_id = $%d" % (len(params) + 1))
            params.append(device_id)
        if metric_name:
            conditions.append("metric_name = $%d" % (len(params) + 1))
            params.append(metric_name)
        if site_id:
            conditions.append("site_id = $%d" % (len(params) + 1))
            params.append(site_id)
        if start:
            conditions.append(f"{time_col} >= $%d" % (len(params) + 1))
            params.append(start)
        if end:
            conditions.append(f"{time_col} < $%d" % (len(params) + 1))
            params.append(end)
        where = " AND ".join(conditions) if conditions else "TRUE"
        params.append(limit)
        sql = f"SELECT {time_col} AS time, device_id, metric_name, {value_col} AS value FROM {table} WHERE {where} ORDER BY {time_col} DESC LIMIT $%d"
        rows = await self._pool.fetch(sql, *params)
        return [dict(r) for r in rows]

    async def query_top_talkers(
        self, start: str, end: str, limit: int = 10, site_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Top talkers by bytes in the time window (uses flows_1m rollup)."""
        conditions = ["bucket >= $1", "bucket < $2"]
        params: list[Any] = [start, end]
        if site_id:
            conditions.append("site_id = $%d" % (len(params) + 1))
            params.append(site_id)
        where = " AND ".join(conditions)
        params.append(limit)
        sql = f"""
            SELECT src_ip, SUM(total_bytes) AS bytes, SUM(total_packets) AS packets
            FROM flows_1m
            WHERE {where}
            GROUP BY src_ip
            ORDER BY bytes DESC
            LIMIT $%d
        """
        rows = await self._pool.fetch(sql, *params)
        return [dict(r) for r in rows]

    async def write_audit_log(
        self, actor: str, action: str, result: str,
        resource: str | None = None, ip_address: str | None = None,
        user_agent: str | None = None, details: dict | None = None,
    ) -> int:
        """Write an immutable audit log entry with hash chaining."""
        details = details or {}
        # Get previous hash (most recent)
        prev_hash = await self._pool.fetchval(
            "SELECT curr_hash FROM audit_log ORDER BY id DESC LIMIT 1"
        ) or "GENESIS"
        # Compute current hash
        import hashlib
        canonical = json.dumps(details, sort_keys=True)
        curr_hash = hashlib.sha256(f"{prev_hash}|{actor}|{action}|{canonical}".encode()).hexdigest()
        # Insert
        await self._pool.execute(
            """INSERT INTO audit_log
               (actor, action, resource, ip_address, user_agent, result, details, prev_hash, curr_hash)
               VALUES ($1, $2, $3, $4::inet, $5, $6, $7::jsonb, $8, $9)""",
            actor, action, resource, ip_address, user_agent, result,
            json.dumps(details), prev_hash, curr_hash,
        )
        return 1
