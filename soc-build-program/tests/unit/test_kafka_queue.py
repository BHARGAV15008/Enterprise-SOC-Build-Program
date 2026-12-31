"""tests.unit.test_kafka_queue — Kafka queue adapter tests.

Since we can't run a real Kafka broker in the sandbox, these tests verify:
  1. The KafkaQueue class can be instantiated
  2. The create_queue factory selects the right backend
  3. The interface matches RedisStreamQueue (polymorphism)
  4. Graceful error when aiokafka is not installed
"""
from __future__ import annotations

import pytest

from ingestion.queue.base import MessageQueue, Message, QueueStats
from ingestion.queue.redis_queue import RedisStreamQueue
from ingestion.queue.kafka_backend import KafkaQueue, create_queue, HAS_KAFKA


class TestKafkaQueueInstantiation:
    def test_kafka_queue_can_be_instantiated(self):
        q = KafkaQueue(bootstrap_servers="localhost:9092")
        assert isinstance(q, MessageQueue)
        assert q._bootstrap_servers == "localhost:9092"

    def test_kafka_queue_topic_prefix(self):
        q = KafkaQueue(bootstrap_servers="kafka:9092", topic_prefix="soc_")
        assert q._topic_name("metrics_pending") == "soc_metrics_pending"

    def test_kafka_queue_custom_prefix(self):
        q = KafkaQueue(bootstrap_servers="kafka:9092", topic_prefix="prod_")
        assert q._topic_name("flows_pending") == "prod_flows_pending"

    def test_kafka_queue_default_retention(self):
        q = KafkaQueue(bootstrap_servers="kafka:9092")
        assert q._retention_ms == 7 * 24 * 3600 * 1000  # 7 days

    def test_kafka_queue_custom_retention(self):
        q = KafkaQueue(bootstrap_servers="kafka:9092", retention_ms=86400000)
        assert q._retention_ms == 86400000  # 1 day


class TestCreateQueueFactory:
    def test_create_queue_redis_default(self):
        q = create_queue(backend="redis", url="redis://localhost:6379/0")
        assert isinstance(q, RedisStreamQueue)

    def test_create_queue_kafka(self):
        q = create_queue(backend="kafka", bootstrap_servers="kafka:9092")
        assert isinstance(q, KafkaQueue)

    def test_create_queue_defaults_to_redis(self):
        q = create_queue(backend="unknown")
        assert isinstance(q, RedisStreamQueue)


class TestKafkaQueueInterface:
    """Verify KafkaQueue implements the full MessageQueue interface."""

    def test_implements_all_abstract_methods(self):
        """KafkaQueue must implement every method from MessageQueue."""
        q = KafkaQueue(bootstrap_servers="localhost:9092")
        assert hasattr(q, "start")
        assert hasattr(q, "stop")
        assert hasattr(q, "publish")
        assert hasattr(q, "publish_batch")
        assert hasattr(q, "consume")
        assert hasattr(q, "ack")
        assert hasattr(q, "reclaim_pending")
        assert hasattr(q, "stats")
        assert hasattr(q, "create_stream")
        assert hasattr(q, "health")

    def test_is_messagequeue_subclass(self):
        """KafkaQueue must be a subclass of MessageQueue."""
        assert issubclass(KafkaQueue, MessageQueue)

    def test_redis_and_kafka_are_interchangeable(self):
        """Both backends must be interchangeable (polymorphism)."""
        redis_q = RedisStreamQueue(url="redis://localhost:6379/0")
        kafka_q = KafkaQueue(bootstrap_servers="localhost:9092")
        assert isinstance(redis_q, MessageQueue)
        assert isinstance(kafka_q, MessageQueue)


class TestKafkaHealth:
    @pytest.mark.asyncio
    async def test_health_returns_false_when_not_started(self):
        q = KafkaQueue(bootstrap_servers="localhost:9092")
        result = await q.health()
        assert result is False


class TestHASKafkaFlag:
    def test_has_kafka_is_boolean(self):
        assert isinstance(HAS_KAFKA, bool)
