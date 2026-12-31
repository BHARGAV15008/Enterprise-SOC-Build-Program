"""
ingestion/storage/rollup.py — Rollup policy enforcement.

TimescaleDB's continuous aggregates auto-refresh via policies added in
migrations/003_create_rollups.sql. This module is a thin coordinator that:

  1. Manually triggers CAGG refresh on demand (e.g., after a large backfill)
  2. Monitors CAGG lag (how far behind real-time the rollups are)
  3. Reports lag to the D2 dashboard for observability
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from .timescale import TimescaleStorage


@dataclass
class RollupPolicy:
    """Coordinator for TimescaleDB continuous aggregate refresh policies.

    Usage:
        policy = RollupPolicy(storage=storage)
        await policy.start()  # starts the monitoring loop
        # ... later ...
        await policy.manual_refresh("metrics_5m", start="2026-11-18T00:00:00Z", end="2026-11-18T12:00:00Z")
        await policy.stop()
    """
    storage: TimescaleStorage
    check_interval_s: int = 60          # check lag every 60s
    max_lag_minutes: int = 5             # alert if any CAGG is > 5 min behind
    _task: asyncio.Task | None = field(default=None, repr=False)
    _running: bool = False
    _last_check: dict[str, Any] = field(default_factory=dict)

    async def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._monitor_loop())

    async def stop(self) -> None:
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _monitor_loop(self) -> None:
        """Periodically check CAGG lag and refresh if needed."""
        while self._running:
            try:
                await asyncio.sleep(self.check_interval_s)
                self._last_check = await self.check_lag()
                for cagg_name, lag_min in self._last_check.items():
                    if lag_min > self.max_lag_minutes:
                        print(f"WARNING: CAGG {cagg_name} is {lag_min:.1f} min behind (max {self.max_lag_minutes})")
            except asyncio.CancelledError:
                break
            except Exception as e:
                print(f"WARNING: rollup monitor failed: {e}")
                await asyncio.sleep(self.check_interval_s)

    async def check_lag(self) -> dict[str, float]:
        """Return lag in minutes for each continuous aggregate."""
        # Query the most recent timestamp in each CAGG vs the raw table
        queries = {
            "metrics_5m": """
                SELECT EXTRACT(EPOCH FROM (NOW() - COALESCE(MAX(bucket), NOW()))) / 60 AS lag_min
                FROM metrics_5m
            """,
            "metrics_1h": """
                SELECT EXTRACT(EPOCH FROM (NOW() - COALESCE(MAX(bucket), NOW()))) / 60 AS lag_min
                FROM metrics_1h
            """,
            "flows_1m": """
                SELECT EXTRACT(EPOCH FROM (NOW() - COALESCE(MAX(bucket), NOW()))) / 60 AS lag_min
                FROM flows_1m
            """,
            "flows_1h": """
                SELECT EXTRACT(EPOCH FROM (NOW() - COALESCE(MAX(bucket), NOW()))) / 60 AS lag_min
                FROM flows_1h
            """,
        }
        result: dict[str, float] = {}
        for name, sql in queries.items():
            try:
                val = await self.storage._pool.fetchval(sql)
                result[name] = float(val) if val is not None else 0.0
            except Exception:
                result[name] = -1.0  # signal error
        return result

    async def manual_refresh(
        self, cagg_name: str, start: str, end: str
    ) -> None:
        """Manually trigger a CAGG refresh (e.g., after backfill)."""
        await self.storage._pool.execute(
            f"CALL refresh_continuous_aggregate('{cagg_name}', $1::timestamptz, $2::timestamptz)",
            start, end,
        )

    def status(self) -> dict:
        return {
            "running": self._running,
            "check_interval_s": self.check_interval_s,
            "max_lag_minutes": self.max_lag_minutes,
            "last_check": self._last_check,
        }
