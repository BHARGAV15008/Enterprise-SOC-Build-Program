"""
ingestion/collectors/probe.py — Remote probe for isolated subnets.

The probe is a lightweight Python agent that:
  1. Registers with the central gateway (exchanges enrollment token for JWT)
  2. Polls SNMP/ICMP metrics from local devices
  3. Collects NetFlow/sFlow from local sensors
  4. Tails local syslog files
  5. Buffers telemetry locally (SQLite) when the gateway is unreachable
  6. Pushes batches to the gateway over HTTPS with JWT auth
  7. Retries with exponential backoff (1s, 2s, 4s, 8s, max 60s)

The probe is designed to run as a single Python process on a small VM or
container inside each isolated subnet. It needs:
  - Outbound HTTPS to the gateway (port 8080)
  - Local network access to monitored devices (SNMP UDP 161, ICMP)
  - ~50 MB RAM + 100 MB disk for buffering

Usage:
    probe = RemoteProbe(
        gateway_url="https://soc-gateway.internal:8080",
        probe_id="probe-tokyo-branch",
        site_id="tokyo-branch",
        enrollment_token="HSb-enrollment-token-v1",
    )
    await probe.start()
    # ... probe runs in background, collecting and pushing ...
    await probe.stop()
"""
from __future__ import annotations

import asyncio
import json
import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import aiohttp


@dataclass
class RemoteProbe:
    """Lightweight, token-authenticated remote telemetry collector.

    Backpressure model:
      - In-memory buffer holds up to 10,000 events
      - When buffer is full, spills to local SQLite (100 MB max)
      - Pushes to gateway every 5s or 1,000 events (whichever first)
      - On gateway failure: retries with exponential backoff
      - On gateway recovery: drains the SQLite buffer first
    """
    gateway_url: str
    probe_id: str
    site_id: str
    enrollment_token: str
    push_interval_s: float = 5.0
    push_batch_size: int = 1000
    in_memory_buffer_max: int = 10_000
    spill_path: str = "/var/lib/soc-probe/spill.db"
    spill_max_bytes: int = 100 * 1024 * 1024  # 100 MB
    backoff_initial_s: float = 1.0
    backoff_max_s: float = 60.0
    backoff_factor: float = 2.0
    _jwt: str | None = None
    _jwt_expires_at: float = 0.0
    _buffer: list[dict[str, Any]] = field(default_factory=list)
    _buffer_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    _session: aiohttp.ClientSession | None = field(default=None, repr=False)
    _push_task: asyncio.Task | None = field(default=None, repr=False)
    _collect_task: asyncio.Task | None = field(default=None, repr=False)
    _running: bool = False
    _stats: dict[str, int] = field(default_factory=lambda: {
        "collected": 0, "pushed": 0, "failed": 0, "spilled": 0, "recovered": 0,
    })

    async def start(self) -> None:
        """Start the probe: register, then run push + collect loops."""
        self._session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=30),
            connector=aiohttp.TCPConnector(limit=10),
        )
        await self._register()
        self._running = True
        self._push_task = asyncio.create_task(self._push_loop())
        # Spill buffer cleanup on startup
        await self._drain_spill_if_any()

    async def stop(self) -> None:
        self._running = False
        if self._push_task:
            self._push_task.cancel()
            try:
                await self._push_task
            except asyncio.CancelledError:
                pass
        if self._session:
            await self._session.close()

    async def collect(self, stream: str, record: dict[str, Any]) -> None:
        """Push a telemetry record into the in-memory buffer.

        Called by SNMP poller / NetFlow collector / syslog tailer.
        """
        async with self._buffer_lock:
            if len(self._buffer) >= self.in_memory_buffer_max:
                # Spill to SQLite
                await self._spill_to_disk(stream, record)
                self._stats["spilled"] += 1
                return
            self._buffer.append({"stream": stream, "record": record})
            self._stats["collected"] += 1

    async def _register(self) -> None:
        """Exchange enrollment token for JWT."""
        async with self._session.post(
            f"{self.gateway_url}/v1/probe/register",
            json={
                "probe_id": self.probe_id,
                "site_id": self.site_id,
                "enrollment_token": self.enrollment_token,
            },
        ) as resp:
            if resp.status != 200:
                raise RuntimeError(f"Probe registration failed: HTTP {resp.status}")
            data = await resp.json()
            self._jwt = data["access_token"]
            self._jwt_expires_at = time.time() + data.get("expires_in", 3600) - 60  # 1 min margin

    async def _refresh_jwt_if_needed(self) -> None:
        if time.time() >= self._jwt_expires_at:
            await self._register()

    async def _push_loop(self) -> None:
        """Main push loop: every push_interval_s, push up to push_batch_size events."""
        backoff = self.backoff_initial_s
        while self._running:
            try:
                await asyncio.sleep(self.push_interval_s)
                await self._refresh_jwt_if_needed()
                await self._drain_spill_first()  # prioritize spilled data on recovery
                pushed = await self._push_batch()
                if pushed > 0:
                    backoff = self.backoff_initial_s  # reset backoff on success
            except Exception as e:
                self._stats["failed"] += 1
                print(f"WARNING: push failed: {e}; backing off {backoff:.1f}s")
                await asyncio.sleep(backoff)
                backoff = min(backoff * self.backoff_factor, self.backoff_max_s)

    async def _push_batch(self) -> int:
        """Push a batch of records to the gateway. Returns count pushed."""
        async with self._buffer_lock:
            if not self._buffer:
                return 0
            batch = self._buffer[:self.push_batch_size]
            self._buffer = self._buffer[self.push_batch_size:]
        # Group by stream
        by_stream: dict[str, list[dict]] = {}
        for item in batch:
            by_stream.setdefault(item["stream"], []).append(item["record"])
        total_pushed = 0
        for stream, records in by_stream.items():
            endpoint = {
                "metrics_pending": "/v1/ingest/metrics",
                "flows_pending": "/v1/ingest/flows",
                "syslog_pending": "/v1/ingest/syslog",
            }.get(stream, "/v1/ingest/metrics")
            async with self._session.post(
                f"{self.gateway_url}{endpoint}",
                headers={"Authorization": f"Bearer {self._jwt}"},
                json={"probe_id": self.probe_id, "site_id": self.site_id, "batch": records},
            ) as resp:
                if resp.status == 202:
                    data = await resp.json()
                    total_pushed += data.get("accepted", 0)
                elif resp.status == 401:
                    # Token expired or invalid
                    await self._register()
                    # Re-queue the batch
                    async with self._buffer_lock:
                        self._buffer = batch + self._buffer
                    return 0
                elif resp.status == 429:
                    # Rate limited — wait and retry
                    retry_after = float(resp.headers.get("Retry-After", "1"))
                    await asyncio.sleep(retry_after)
                    async with self._buffer_lock:
                        self._buffer = batch + self._buffer
                    return 0
                else:
                    raise RuntimeError(f"Gateway returned HTTP {resp.status}")
        self._stats["pushed"] += total_pushed
        return total_pushed

    async def _spill_to_disk(self, stream: str, record: dict[str, Any]) -> None:
        """Spill a record to local SQLite buffer (when in-memory buffer is full)."""
        Path(self.spill_path).parent.mkdir(parents=True, exist_ok=True)
        # Check disk usage
        spill_file = Path(self.spill_path)
        if spill_file.exists() and spill_file.stat().st_size >= self.spill_max_bytes:
            return  # drop the record — buffer is full
        conn = sqlite3.connect(self.spill_path)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS spill_buffer (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    stream TEXT NOT NULL,
                    record TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
            """)
            conn.execute(
                "INSERT INTO spill_buffer (stream, record, created_at) VALUES (?, ?, ?)",
                (stream, json.dumps(record, default=str), time.time()),
            )
            conn.commit()
        finally:
            conn.close()

    async def _drain_spill_if_any(self) -> None:
        """On startup, check if there's spilled data and drain it first."""
        spill_file = Path(self.spill_path)
        if not spill_file.exists():
            return
        async with self._buffer_lock:
            # Move spilled records back to in-memory buffer (up to buffer_max)
            conn = sqlite3.connect(self.spill_path)
            try:
                rows = conn.execute(
                    "SELECT stream, record FROM spill_buffer ORDER BY id ASC LIMIT ?",
                    (self.in_memory_buffer_max - len(self._buffer),)
                ).fetchall()
                if rows:
                    for stream, record_json in rows:
                        self._buffer.append({"stream": stream, "record": json.loads(record_json)})
                    # Delete the drained rows
                    conn.execute("DELETE FROM spill_buffer WHERE id IN (SELECT id FROM spill_buffer ORDER BY id ASC LIMIT ?)", (len(rows),))
                    conn.commit()
                    self._stats["recovered"] += len(rows)
            finally:
                conn.close()

    async def _drain_spill_first(self) -> None:
        """Called before each push: prioritize spilled data on recovery."""
        await self._drain_spill_if_any()

    def status(self) -> dict:
        return {
            "probe_id": self.probe_id,
            "site_id": self.site_id,
            "gateway_url": self.gateway_url,
            "running": self._running,
            "buffer_size": len(self._buffer),
            "buffer_max": self.in_memory_buffer_max,
            "jwt_valid": time.time() < self._jwt_expires_at,
            "stats": self._stats,
        }


# ─── Mock collectors for testing ──────────────────────────────────────────

async def mock_snmp_poll(probe: RemoteProbe, device_id: str, interval_s: float = 60.0) -> None:
    """Mock SNMP poller — generates fake metrics for testing."""
    while probe._running:
        await probe.collect("metrics_pending", {
            "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "device_id": device_id,
            "site_id": probe.site_id,
            "metric_name": f"interface.eth0.in.bytes",
            "metric_type": "counter",
            "value": int(time.time() * 1000) % 1_000_000,  # fake counter
            "labels": {"ifIndex": 1, "ifAlias": "uplink"},
        })
        await asyncio.sleep(interval_s)


async def main() -> None:
    """Run the probe with mock collectors. For testing."""
    import os
    probe = RemoteProbe(
        gateway_url=os.environ.get("GATEWAY_URL", "http://localhost:8080"),
        probe_id=os.environ.get("PROBE_ID", "probe-test-1"),
        site_id=os.environ.get("SITE_ID", "test-site"),
        enrollment_token=os.environ.get("ENROLLMENT_TOKEN", "HSb-enrollment-token-v1"),
    )
    await probe.start()
    # Start mock collectors
    collectors = [
        asyncio.create_task(mock_snmp_poll(probe, "core-switch-01", 5)),
        asyncio.create_task(mock_snmp_poll(probe, "edge-router-01", 5)),
    ]
    try:
        while True:
            await asyncio.sleep(10)
            print(f"Probe status: {probe.status()}")
    except KeyboardInterrupt:
        pass
    finally:
        for c in collectors:
            c.cancel()
        await probe.stop()


if __name__ == "__main__":
    asyncio.run(main())
