"""
ingestion/queue/base.py — Abstract queue interface.

The interface is intentionally minimal so we can swap Redis Streams (default)
for Kafka (high-volume production) without touching workers.
"""
from __future__ import annotations

import abc
import json
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator


@dataclass
class Message:
    """A single message on the queue."""
    id: str                                  # unique message ID (set by queue)
    stream: str                              # which stream this came from
    payload: dict[str, Any]                  # decoded JSON body
    delivered_at: float                      # producer-side timestamp
    consumer: str | None = None              # consumer name (set on read)

    @classmethod
    def from_raw(cls, stream: str, msg_id: str, raw: dict[str, Any]) -> "Message":
        return cls(
            id=msg_id,
            stream=stream,
            payload=raw,
            delivered_at=time.time(),
        )


@dataclass
class QueueStats:
    """Queue health stats for observability."""
    stream: str
    pending_count: int                       # messages awaiting ack
    consumer_groups: int
    total_messages: int                      # lifetime messages added
    last_message_at: float | None = None


class MessageQueue(abc.ABC):
    """Abstract message queue interface.

    Implementations:
      - RedisStreamQueue (default; supports up to ~100k msgs/sec)
      - KafkaQueue (production > 100k msgs/sec — out of scope for Phase 1)
    """

    @abc.abstractmethod
    async def start(self) -> None: ...

    @abc.abstractmethod
    async def stop(self) -> None: ...

    @abc.abstractmethod
    async def publish(self, stream: str, payload: dict[str, Any]) -> str:
        """Publish a single message. Returns the message ID."""
        ...

    @abc.abstractmethod
    async def publish_batch(self, stream: str, payloads: list[dict[str, Any]]) -> list[str]:
        """Publish multiple messages atomically. Returns list of message IDs."""
        ...

    @abc.abstractmethod
    async def consume(
        self, stream: str, group: str, consumer: str, count: int = 100, block_ms: int = 5000
    ) -> list[Message]:
        """Read up to `count` messages from a consumer group. Blocks up to `block_ms`."""
        ...

    @abc.abstractmethod
    async def ack(self, stream: str, group: str, message_ids: list[str]) -> int:
        """Acknowledge messages (remove from pending list). Returns count acked."""
        ...

    @abc.abstractmethod
    async def reclaim_pending(
        self, stream: str, group: str, consumer: str, idle_ms: int = 60_000
    ) -> list[Message]:
        """Reclaim messages pending for > idle_ms. For crash recovery."""
        ...

    @abc.abstractmethod
    async def stats(self, stream: str, group: str | None = None) -> QueueStats: ...

    @abc.abstractmethod
    async def create_stream(self, stream: str) -> None:
        """Ensure a stream exists (idempotent)."""
        ...
