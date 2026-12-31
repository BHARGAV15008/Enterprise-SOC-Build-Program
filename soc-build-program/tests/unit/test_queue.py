"""tests/unit/test_queue.py — Unit tests for the Redis Streams queue (uses fakeredis)."""
from __future__ import annotations

import asyncio

import pytest
import pytest_asyncio
from fakeredis import aioredis as fake_aioredis

from ingestion.queue import RedisStreamQueue
from ingestion.queue.base import Message


@pytest_asyncio.fixture
async def queue():
    """A RedisStreamQueue backed by fakeredis (in-memory, no Redis needed)."""
    # Monkey-patch the redis.from_url to return fakeredis
    import redis.asyncio as real_aioredis
    original_from_url = real_aioredis.from_url
    fake_client = fake_aioredis.FakeRedis(decode_responses=True)
    real_aioredis.from_url = lambda *args, **kwargs: fake_client

    q = RedisStreamQueue(url="redis://fake/0")
    await q.start()
    yield q
    await q.stop()
    # Restore
    real_aioredis.from_url = original_from_url


@pytest.mark.asyncio
async def test_publish_single_message(queue):
    msg_id = await queue.publish("test_stream", {"metric": "cpu", "value": 42})
    assert isinstance(msg_id, str)
    assert len(msg_id) > 0


@pytest.mark.asyncio
async def test_publish_batch_atomic(queue):
    payloads = [{"i": i} for i in range(10)]
    ids = await queue.publish_batch("test_stream", payloads)
    assert len(ids) == 10
    assert all(isinstance(i, str) for i in ids)


@pytest.mark.asyncio
async def test_consume_returns_published_messages(queue):
    await queue.create_stream("consume_test")
    await queue.publish("consume_test", {"key": "value1"})
    await queue.publish("consume_test", {"key": "value2"})

    messages = await queue.consume(
        "consume_test", group="test-group", consumer="c1", count=10, block_ms=100
    )
    assert len(messages) == 2
    assert messages[0].payload["key"] in ("value1", "value2")
    assert messages[0].consumer == "c1"


@pytest.mark.asyncio
async def test_ack_removes_from_pending(queue):
    await queue.create_stream("ack_test")
    msg_id = await queue.publish("ack_test", {"x": 1})
    messages = await queue.consume("ack_test", "ack-group", "c1", count=1, block_ms=100)
    assert len(messages) == 1

    acked = await queue.ack("ack_test", "ack-group", [messages[0].id])
    assert acked == 1

    # Subsequent consume with > should return nothing (no new messages)
    new_messages = await queue.consume("ack_test", "ack-group", "c1", count=1, block_ms=100)
    assert len(new_messages) == 0


@pytest.mark.asyncio
async def test_unacked_messages_remain_in_pending(queue):
    await queue.create_stream("pending_test")
    await queue.publish("pending_test", {"x": 1})
    messages = await queue.consume("pending_test", "g1", "c1", count=1, block_ms=100)
    assert len(messages) == 1

    # Don't ack — message should remain pending
    stats = await queue.stats("pending_test", "g1")
    assert stats.pending_count == 1


@pytest.mark.asyncio
async def test_create_stream_idempotent(queue):
    await queue.create_stream("idem_test")
    await queue.create_stream("idem_test")  # should not raise
    await queue.create_stream("idem_test")  # should not raise
    msg_id = await queue.publish("idem_test", {"a": 1})
    assert msg_id


@pytest.mark.asyncio
async def test_consume_with_no_messages_returns_empty(queue):
    await queue.create_stream("empty_test")
    messages = await queue.consume("empty_test", "g1", "c1", count=10, block_ms=100)
    assert messages == []


@pytest.mark.asyncio
async def test_stats_returns_queue_stats(queue):
    await queue.create_stream("stats_test")
    await queue.publish("stats_test", {"x": 1})
    stats = await queue.stats("stats_test")
    assert stats.stream == "stats_test"
    assert stats.total_messages >= 1


@pytest.mark.asyncio
async def test_message_from_raw_decodes_payload():
    msg = Message.from_raw(stream="test", msg_id="123", raw={"key": "value"})
    assert msg.id == "123"
    assert msg.stream == "test"
    assert msg.payload == {"key": "value"}
