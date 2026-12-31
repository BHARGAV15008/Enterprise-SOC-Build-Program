"""
ingestion/workers/rollup_worker.py — Monitors TimescaleDB continuous aggregates
and triggers refresh policies. Light wrapper around RollupPolicy.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass

from ..storage import TimescaleStorage, RollupPolicy


@dataclass
class RollupWorker:
    """Background worker that monitors + triggers CAGG refresh.

    TimescaleDB's continuous aggregate policies auto-refresh via the
    policies added in 003_create_rollups.sql. This worker is a thin coordinator
    that:
      1. Monitors CAGG lag (how far behind real-time the rollups are)
      2. Manually triggers refresh on demand (e.g., after backfill)
      3. Reports status to the gateway's /v1/stats endpoint
    """
    storage: TimescaleStorage
    check_interval_s: int = 60
    max_lag_minutes: int = 5
    _policy: RollupPolicy | None = None
    _running: bool = False

    async def start(self) -> None:
        self._policy = RollupPolicy(
            storage=self.storage,
            check_interval_s=self.check_interval_s,
            max_lag_minutes=self.max_lag_minutes,
        )
        await self._policy.start()
        self._running = True

    async def stop(self) -> None:
        self._running = False
        if self._policy is not None:
            await self._policy.stop()

    async def run(self) -> None:
        await self.start()
        try:
            while self._running:
                await asyncio.sleep(60)
        finally:
            await self.stop()

    def status(self) -> dict:
        return {
            "running": self._running,
            "policy": self._policy.status() if self._policy else None,
        }
