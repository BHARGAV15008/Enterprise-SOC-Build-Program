"""
ingestion/workers/poller_worker.py — Consumes metrics from the queue and writes
them to TimescaleDB via the batch writer.

Each worker instance:
  - Joins the "pollers" consumer group on the "metrics_pending" stream
  - Reads up to 100 messages per cycle
  - Pushes them to a BatchWriter (which flushes every 5k rows or 100ms)
  - Acks the messages after the batch writer accepts them
  - Handles crash recovery via the pending entries list (PEL)
"""
from __future__ import annotations

import asyncio
import os
import signal
import time
from dataclasses import dataclass, field
from typing import Any

from ..queue import MessageQueue, Message
from ..storage import TimescaleStorage, BatchWriter


@dataclass
class PollerWorker:
    """Consumer of the metrics_pending stream → writes to TimescaleDB."""
    queue: MessageQueue
    storage: TimescaleStorage
    worker_id: str = "poller-1"
    group: str = "pollers"
    stream: str = "metrics_pending"
    batch_size: int = 100                # messages per consume() call
    batch_writer: BatchWriter | None = None
    _running: bool = False
    _processed: int = 0
    _errors: int = 0
    _last_message_at: float = 0.0

    async def start(self) -> None:
        await self.queue.create_stream(self.stream)
        # Initialize batch writer (flushes every 5k rows or 100ms)
        self.batch_writer = BatchWriter(
            storage=self.storage,
            table="network_metrics",
            batch_size=5000,
            flush_interval_ms=100,
        )
        await self.batch_writer.start()
        self._running = True

    async def stop(self) -> None:
        self._running = False
        if self.batch_writer is not None:
            await self.batch_writer.stop()

    async def run(self) -> None:
        """Main consumer loop. Runs until stop() is called."""
        await self.start()
        try:
            while self._running:
                # Reclaim any pending messages from crashed workers (60s idle)
                reclaimed = await self.queue.reclaim_pending(
                    self.stream, self.group, self.worker_id, idle_ms=60_000
                )
                if reclaimed:
                    await self._process_batch(reclaimed)
                # Read new messages (blocks up to 5s)
                messages = await self.queue.consume(
                    self.stream, self.group, self.worker_id,
                    count=self.batch_size, block_ms=5000,
                )
                if messages:
                    await self._process_batch(messages)
        finally:
            await self.stop()

    async def _process_batch(self, messages: list[Message]) -> None:
        """Push messages to the batch writer; ack on success."""
        ack_ids: list[str] = []
        for msg in messages:
            try:
                # The payload IS the metric record
                accepted = await self.batch_writer.push(msg.payload)
                if accepted:
                    ack_ids.append(msg.id)
                else:
                    # Backpressure: don't ack, will be redelivered
                    self._errors += 1
                    await asyncio.sleep(0.01)
            except Exception as e:
                self._errors += 1
                print(f"ERROR: worker {self.worker_id} failed to push message {msg.id}: {e}")
        # Acknowledge the messages we successfully pushed
        if ack_ids:
            try:
                acked = await self.queue.ack(self.stream, self.group, ack_ids)
                self._processed += acked
                self._last_message_at = time.monotonic()
            except Exception as e:
                print(f"ERROR: worker {self.worker_id} failed to ack {len(ack_ids)} messages: {e}")

    def status(self) -> dict:
        return {
            "worker_id": self.worker_id,
            "stream": self.stream,
            "group": self.group,
            "running": self._running,
            "processed": self._processed,
            "errors": self._errors,
            "last_message_at": self._last_message_at,
            "batch_writer": self.batch_writer.status() if self.batch_writer else None,
        }


async def main() -> None:
    """Run a poller worker. For Docker / direct execution."""
    redis_url = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    pg_dsn = os.environ.get("TIMESCALE_DSN", "postgresql://soc:soc@localhost:5432/soc")
    worker_id = os.environ.get("WORKER_ID", "poller-1")

    queue = RedisStreamQueue if redis_url.startswith("redis") else None
    from ..queue import RedisStreamQueue as RSQ
    q = RSQ(url=redis_url)
    await q.start()

    storage = TimescaleStorage(dsn=pg_dsn)
    await storage.start()

    worker = PollerWorker(queue=q, storage=storage, worker_id=worker_id)

    # Handle graceful shutdown
    loop = asyncio.get_event_loop()
    stop_event = asyncio.Event()

    def _signal_handler() -> None:
        print(f"\n[{worker_id}] received shutdown signal; stopping...")
        stop_event.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, _signal_handler)

    # Run worker in background
    worker_task = asyncio.create_task(worker.run())

    # Wait for shutdown signal
    await stop_event.wait()
    await worker.stop()
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass

    await q.stop()
    await storage.stop()
    print(f"[{worker_id}] shutdown complete")


if __name__ == "__main__":
    asyncio.run(main())
