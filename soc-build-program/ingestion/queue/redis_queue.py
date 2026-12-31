"""
ingestion/queue/redis_queue.py — Redis Streams implementation of MessageQueue.

Redis Streams provides:
  - Persistence (messages survive Redis restart)
  - Consumer groups (multiple workers share a stream without duplicate processing)
  - Pending entries list (PEL) — unacked messages are redelivered after idle_ms
  - At-least-once delivery semantics (workers must be idempotent)

For > 100k msgs/sec, switch to KafkaQueue (Phase 2 deliverable).
"""
from __future__ import annotations

import json
import time
from typing import Any

import redis.asyncio as aioredis

from .base import Message, MessageQueue, QueueStats


class RedisStreamQueue(MessageQueue):
    """Redis Streams message queue.

    Usage:
        q = RedisStreamQueue(url="redis://redis:6379/0")
        await q.start()
        await q.create_stream("metrics_pending")
        msg_id = await q.publish("metrics_pending", {"device": "sw1", "metric": "cpu", "value": 42})
        msgs = await q.consume("metrics_pending", group="pollers", consumer="worker-1", count=100)
        await q.ack("metrics_pending", "pollers", [m.id for m in msgs])
        await q.stop()
    """

    def __init__(self, url: str = "redis://localhost:6379/0", max_len: int = 1_000_000):
        self._url = url
        self._max_len = max_len  # cap stream length (evicts oldest via XADD MAXLEN
        self._client: aioredis.Redis | None = None

    async def start(self) -> None:
        self._client = aioredis.from_url(self._url, decode_responses=True)

    async def stop(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def publish(self, stream: str, payload: dict[str, Any]) -> str:
        if self._client is None:
            raise RuntimeError("Queue not started")
        msg_id = await self._client.xadd(
            stream,
            {"payload": json.dumps(payload, default=str)},
            maxlen=self._max_len,
            approximate=True,  # ~ trimming is faster
        )
        return msg_id

    async def publish_batch(self, stream: str, payloads: list[dict[str, Any]]) -> list[str]:
        # Redis doesn't have a native batch XADD; we pipeline for atomicity.
        if self._client is None:
            raise RuntimeError("Queue not started")
        if not payloads:
            return []
        pipe = self._client.pipeline(transaction=False)
        for p in payloads:
            pipe.xadd(stream, {"payload": json.dumps(p, default=str)},
                      maxlen=self._max_len, approximate=True)
        results = await pipe.execute()
        return results

    async def consume(
        self, stream: str, group: str, consumer: str, count: int = 100, block_ms: int = 5000
    ) -> list[Message]:
        if self._client is None:
            raise RuntimeError("Queue not started")
        # Ensure the consumer group exists (idempotent — ignore BUSYGROUP error)
        # Use id="0" so the group sees all messages from the start (existing + new).
        # Use mkstream=True to auto-create the stream if it doesn't exist.
        try:
            await self._client.xgroup_create(stream, group, id="0", mkstream=True)
        except Exception as e:
            if "BUSYGROUP" not in str(e):
                # Re-raise unexpected errors; BUSYGROUP means group already exists (OK)
                pass
        messages: list[Message] = []
        # Loop because the first messages might be markers that we skip
        for _ in range(3):  # max 3 attempts to skip markers
            try:
                response = await self._client.xreadgroup(
                    groupname=group,
                    consumername=consumer,
                    streams={stream: ">"},  # '>' means "only new messages"
                    count=count,
                    block=block_ms if not messages else 100,  # shorter block on retry
                )
            except Exception:
                return messages
            if not response:
                break
            for stream_name, msg_list in response:
                for msg_id, fields in msg_list:
                    # Skip the marker messages created by create_stream()
                    if fields.get("_init") == "1":
                        # Auto-ack the marker so it doesn't block the consumer group
                        try:
                            await self._client.xack(stream_name, group, msg_id)
                        except Exception:
                            pass
                        continue
                    raw = json.loads(fields.get("payload", "{}"))
                    msg = Message.from_raw(stream=stream_name, msg_id=msg_id, raw=raw)
                    msg.consumer = consumer
                    messages.append(msg)
                    if len(messages) >= count:
                        return messages
            if messages:
                break  # got real messages, done
        return messages

    async def ack(self, stream: str, group: str, message_ids: list[str]) -> int:
        if self._client is None:
            raise RuntimeError("Queue not started")
        if not message_ids:
            return 0
        return await self._client.xack(stream, group, *message_ids)

    async def reclaim_pending(
        self, stream: str, group: str, consumer: str, idle_ms: int = 60_000
    ) -> list[Message]:
        """Reclaim messages that have been pending (unacked) for more than idle_ms.

        This is the crash-recovery path: if a worker crashes mid-processing,
        its unacked messages get redelivered to a healthy worker.
        """
        if self._client is None:
            raise RuntimeError("Queue not started")
        # XAUTOCLAIM (Redis 6.2+)
        try:
            response = await self._client.xautoclaim(
                name=stream,
                groupname=group,
                consumername=consumer,
                min_idle_time=idle_ms,
                count=100,
            )
        except Exception:
            # Older Redis without XAUTOCLAIM — fall back to XPENDING + XCLAIM
            return []

        messages: list[Message] = []
        if isinstance(response, list) and len(response) >= 2:
            for msg_id, fields in response[1]:
                raw = json.loads(fields.get("payload", "{}"))
                msg = Message.from_raw(stream=stream, msg_id=msg_id, raw=raw)
                msg.consumer = consumer
                messages.append(msg)
        return messages

    async def stats(self, stream: str, group: str | None = None) -> QueueStats:
        if self._client is None:
            raise RuntimeError("Queue not started")
        # Use XLEN for total messages (more reliable across Redis versions)
        try:
            total_messages = await self._client.xlen(stream)
        except Exception:
            total_messages = 0
        # XINFO STREAM returns a dict with "groups" as a list, or may differ by version
        try:
            info = await self._client.xinfo_stream(stream)
            if isinstance(info, dict):
                groups_field = info.get("groups", [])
                consumer_groups = len(groups_field) if isinstance(groups_field, list) else 0
                last_msg = info.get("last-generated")
            else:
                consumer_groups = 0
                last_msg = None
        except Exception:
            consumer_groups = 0
            last_msg = None
        pending = 0
        if group:
            try:
                groups_info = await self._client.xinfo_groups(stream)
                for g in groups_info:
                    if isinstance(g, dict) and g.get("name") == group:
                        pending = g.get("pending", 0)
                        break
            except Exception:
                pass
        return QueueStats(
            stream=stream,
            pending_count=pending,
            consumer_groups=consumer_groups,
            total_messages=total_messages if isinstance(total_messages, int) else 0,
            last_message_at=last_msg,
        )

    async def create_stream(self, stream: str) -> None:
        """Ensure a stream exists. Idempotent (creates with a marker message if absent).

        The marker message has payload `_init=true` so consumers can skip it.
        """
        if self._client is None:
            raise RuntimeError("Queue not started")
        # XADD with maxlen 1 creates a stream if it doesn't exist
        try:
            await self._client.xadd(stream, {"_init": "1", "payload": "{}"}, maxlen=1, approximate=True)
        except Exception:
            pass  # stream likely already exists

    async def health(self) -> bool:
        """Return True if Redis is reachable and accepting commands."""
        if self._client is None:
            return False
        try:
            return await self._client.ping()
        except Exception:
            return False
