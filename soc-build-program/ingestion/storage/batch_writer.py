"""
ingestion/storage/batch_writer.py — Batched write buffer for high-volume ingestion.

Accumulates records up to `batch_size` or `flush_interval_ms` (whichever first),
then writes them to TimescaleDB via COPY FROM STDIN (50-100x faster than INSERT).

Backpressure: if the DB write is slow, the buffer keeps growing up to `max_buffer_size`.
When the buffer hits the max, the caller is signaled to slow down (return False from
push()).
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Awaitable

from .timescale import TimescaleStorage


@dataclass
class BatchWriter:
    """Batched write buffer for metrics or flows.

    Usage:
        storage = TimescaleStorage(dsn=...)
        await storage.start()
        writer = BatchWriter(storage=storage, table="network_metrics", batch_size=5000, flush_interval_ms=100)
        await writer.start()
        for metric in incoming_metrics:
            accepted = await writer.push(metric)
            if not accepted:
                # backpressure: slow down producer
                await asyncio.sleep(0.01)
        await writer.stop()
    """
    storage: TimescaleStorage
    table: str                          # "network_metrics" or "flow_records"
    batch_size: int = 5000              # flush when this many records buffered
    flush_interval_ms: int = 100        # flush after this many ms (whichever first)
    max_buffer_size: int = 50_000       # backpressure trigger
    _buffer: list[dict[str, Any]] = field(default_factory=list)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    _flush_task: asyncio.Task | None = field(default=None, repr=False)
    _total_written: int = 0
    _total_batches: int = 0
    _last_flush_at: float = 0.0
    _running: bool = False

    async def start(self) -> None:
        self._running = True
        self._last_flush_at = time.monotonic()
        self._flush_task = asyncio.create_task(self._flush_loop())

    async def stop(self) -> None:
        self._running = False
        if self._flush_task is not None:
            self._flush_task.cancel()
            try:
                await self._flush_task
            except asyncio.CancelledError:
                pass
        # Final flush
        await self._flush()

    async def push(self, record: dict[str, Any]) -> bool:
        """Push a record to the buffer. Returns False if backpressure is active."""
        async with self._lock:
            if len(self._buffer) >= self.max_buffer_size:
                return False  # backpressure: producer should slow down
            self._buffer.append(record)
            if len(self._buffer) >= self.batch_size:
                # Trigger immediate flush (don't wait for the periodic task)
                asyncio.create_task(self._flush())
            return True

    async def _flush_loop(self) -> None:
        """Periodic flush task — runs every flush_interval_ms."""
        interval = self.flush_interval_ms / 1000.0
        while self._running:
            try:
                await asyncio.sleep(interval)
                await self._flush()
            except asyncio.CancelledError:
                break
            except Exception as e:
                # Don't crash the loop on a single failure
                print(f"WARNING: batch flush failed: {e}")
                await asyncio.sleep(interval)

    async def _flush(self) -> int:
        """Flush the buffer to TimescaleDB. Returns count written."""
        async with self._lock:
            if not self._buffer:
                return 0
            batch = self._buffer[:self.batch_size]
            self._buffer = self._buffer[self.batch_size:]
        try:
            if self.table == "network_metrics":
                count = await self.storage.write_metrics(batch)
            elif self.table == "flow_records":
                count = await self.storage.write_flows(batch)
            else:
                raise ValueError(f"Unknown table: {self.table}")
            self._total_written += count
            self._total_batches += 1
            self._last_flush_at = time.monotonic()
            return count
        except Exception as e:
            # Re-queue the batch on failure (at-least-once semantics)
            async with self._lock:
                self._buffer = batch + self._buffer
            raise

    def status(self) -> dict:
        return {
            "table": self.table,
            "buffer_size": len(self._buffer),
            "max_buffer_size": self.max_buffer_size,
            "batch_size": self.batch_size,
            "flush_interval_ms": self.flush_interval_ms,
            "total_written": self._total_written,
            "total_batches": self._total_batches,
            "last_flush_at": self._last_flush_at,
            "running": self._running,
        }
