"""
ingestion/workers/flow_worker.py — Consumes flow records from the queue and
writes them to TimescaleDB. Same pattern as PollerWorker but for the
flow_records table.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

from ..queue import MessageQueue, Message
from ..storage import TimescaleStorage, BatchWriter


@dataclass
class FlowWorker:
    """Consumer of flows_pending → writes to TimescaleDB flow_records."""
    queue: MessageQueue
    storage: TimescaleStorage
    worker_id: str = "flow-1"
    group: str = "flow_workers"
    stream: str = "flows_pending"
    batch_size: int = 1000             # flows are smaller; bigger batch
    batch_writer: BatchWriter | None = None
    _running: bool = False
    _processed: int = 0
    _errors: int = 0

    async def start(self) -> None:
        await self.queue.create_stream(self.stream)
        self.batch_writer = BatchWriter(
            storage=self.storage,
            table="flow_records",
            batch_size=10_000,            # bigger batches for flows
            flush_interval_ms=50,         # faster flush for high volume
        )
        await self.batch_writer.start()
        self._running = True

    async def stop(self) -> None:
        self._running = False
        if self.batch_writer is not None:
            await self.batch_writer.stop()

    async def run(self) -> None:
        await self.start()
        try:
            while self._running:
                reclaimed = await self.queue.reclaim_pending(
                    self.stream, self.group, self.worker_id, idle_ms=60_000
                )
                if reclaimed:
                    await self._process_batch(reclaimed)
                messages = await self.queue.consume(
                    self.stream, self.group, self.worker_id,
                    count=self.batch_size, block_ms=5000,
                )
                if messages:
                    await self._process_batch(messages)
        finally:
            await self.stop()

    async def _process_batch(self, messages: list[Message]) -> None:
        ack_ids: list[str] = []
        for msg in messages:
            try:
                accepted = await self.batch_writer.push(msg.payload)
                if accepted:
                    ack_ids.append(msg.id)
                else:
                    self._errors += 1
                    await asyncio.sleep(0.005)  # tighter backpressure sleep
            except Exception as e:
                self._errors += 1
                print(f"ERROR: flow worker {self.worker_id} failed: {e}")
        if ack_ids:
            try:
                acked = await self.queue.ack(self.stream, self.group, ack_ids)
                self._processed += acked
            except Exception as e:
                print(f"ERROR: flow worker ack failed: {e}")

    def status(self) -> dict:
        return {
            "worker_id": self.worker_id,
            "stream": self.stream,
            "group": self.group,
            "running": self._running,
            "processed": self._processed,
            "errors": self._errors,
            "batch_writer": self.batch_writer.status() if self.batch_writer else None,
        }
