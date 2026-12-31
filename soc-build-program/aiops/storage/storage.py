"""aiops.storage.storage — AIOps persistence layer.

Wraps the existing PostgresPool with AIOps-specific queries.
Reuses the same TimescaleDB instance + database as Phase 1 + Phase 2.
"""
from __future__ import annotations

import json
from typing import Any

from ingestion.resilience.connection_pool import PostgresPool


class AIOpsStorage:
    """TimescaleDB storage for AIOps data (anomaly scores, correlations, RCA, suppressed).

    Usage:
        storage = AIOpsStorage(dsn="postgresql://soc:soc@timescaledb:5432/soc")
        await storage.start()
        await storage.apply_migrations()
        await storage.record_anomaly(anomaly_result)
        await storage.record_correlation(correlation_group)
        await storage.record_rca(rca_result)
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

    async def record_anomaly(self, anomaly: dict) -> None:
        """Record an anomaly score."""
        await self._pool.execute(
            """INSERT INTO anomaly_scores
               (time, device_id, metric_name, score, is_anomaly, expected, observed, algorithm, model_version)
               VALUES (NOW(), $1, $2, $3, $4, $5, $6, $7, $8)""",
            anomaly["device_id"],
            anomaly["metric_name"],
            anomaly["score"],
            anomaly["is_anomaly"],
            anomaly.get("expected"),
            anomaly["observed"],
            anomaly.get("algorithm", "zscore"),
            anomaly.get("model_version", ""),
        )

    async def record_correlation(self, group: dict) -> None:
        """Record a correlation group."""
        await self._pool.execute(
            """INSERT INTO alert_correlations
               (group_id, alert_count, correlation_score, root_device, root_alert_id, member_alerts, status)
               VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7)
               ON CONFLICT (group_id) DO UPDATE SET
                   status = EXCLUDED.status,
                   alert_count = EXCLUDED.alert_count""",
            group["group_id"],
            group["alert_count"],
            group["correlation_score"],
            group.get("root_device"),
            group.get("root_alert_id"),
            json.dumps(group.get("alerts", []), default=str),
            group.get("status", "open"),
        )

    async def record_rca(self, rca: dict) -> None:
        """Record an RCA report."""
        await self._pool.execute(
            """INSERT INTO rca_reports
               (incident_id, affected_device_id, affected_device_hostname, symptom,
                root_cause_device, root_cause_metric, root_cause_score,
                blast_radius, explanation, recommended_action, confidence,
                alert_ids, correlation_group_id)
               VALUES ($1, $2, $3, $4, $5, $6, $7, $8::jsonb, $9, $10, $11, $12::jsonb, $13)
               ON CONFLICT (incident_id) DO UPDATE SET
                   explanation = EXCLUDED.explanation,
                   recommended_action = EXCLUDED.recommended_action,
                   confidence = EXCLUDED.confidence""",
            rca["incident_id"],
            rca["affected_device_id"],
            rca.get("affected_device_hostname", ""),
            rca.get("symptom", ""),
            rca.get("root_cause_device"),
            rca.get("root_cause_metric"),
            rca.get("root_cause_score"),
            json.dumps(rca.get("blast_radius", []), default=str),
            rca.get("explanation", ""),
            rca.get("recommended_action", ""),
            rca.get("confidence", 0.0),
            json.dumps(rca.get("alert_ids", []), default=str),
            rca.get("correlation_group_id"),
        )

    async def record_suppressed_alert(self, suppressed: dict) -> None:
        """Record a suppressed alert."""
        await self._pool.execute(
            """INSERT INTO suppressed_alerts
               (time, alert_id, device_id, rule_id, suppressed_by, suppression_reason, expires_at, original_alert)
               VALUES (NOW(), $1, $2, $3, $4, $5, $6::timestamptz, $7::jsonb)""",
            suppressed["alert_id"],
            suppressed.get("device_id"),
            suppressed.get("rule_id"),
            suppressed["suppressed_by_rule"],
            suppressed.get("suppression_reason", ""),
            suppressed.get("expires_at"),
            json.dumps(suppressed.get("original_alert", {}), default=str),
        )

    async def list_anomalies(
        self, device_id: str | None = None, metric_name: str | None = None,
        is_anomaly_only: bool = True, limit: int = 100
    ) -> list[dict]:
        conditions = []
        params: list[Any] = []
        if device_id:
            conditions.append(f"device_id = ${len(params) + 1}")
            params.append(device_id)
        if metric_name:
            conditions.append(f"metric_name = ${len(params) + 1}")
            params.append(metric_name)
        if is_anomaly_only:
            conditions.append("is_anomaly = TRUE")
        where = " AND ".join(conditions) if conditions else "TRUE"
        params.append(limit)
        rows = await self._pool.fetch(
            f"SELECT * FROM anomaly_scores WHERE {where} ORDER BY time DESC LIMIT ${len(params)}",
            *params
        )
        return [dict(r) for r in rows]

    async def list_correlations(
        self, status: str | None = None, root_device: str | None = None, limit: int = 50
    ) -> list[dict]:
        conditions = []
        params: list[Any] = []
        if status:
            conditions.append(f"status = ${len(params) + 1}")
            params.append(status)
        if root_device:
            conditions.append(f"root_device = ${len(params) + 1}")
            params.append(root_device)
        where = " AND ".join(conditions) if conditions else "TRUE"
        params.append(limit)
        rows = await self._pool.fetch(
            f"SELECT * FROM alert_correlations WHERE {where} ORDER BY created_at DESC LIMIT ${len(params)}",
            *params
        )
        return [dict(r) for r in rows]

    async def get_rca(self, incident_id: str) -> dict | None:
        row = await self._pool.fetchrow(
            "SELECT * FROM rca_reports WHERE incident_id = $1", incident_id
        )
        return dict(row) if row else None

    async def list_rcas(self, limit: int = 50) -> list[dict]:
        rows = await self._pool.fetch(
            "SELECT * FROM rca_reports ORDER BY created_at DESC LIMIT $1", limit
        )
        return [dict(r) for r in rows]

    async def list_suppressed(self, limit: int = 100) -> list[dict]:
        rows = await self._pool.fetch(
            "SELECT * FROM suppressed_alerts ORDER BY time DESC LIMIT $1", limit
        )
        return [dict(r) for r in rows]
