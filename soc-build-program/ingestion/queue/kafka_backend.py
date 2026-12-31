"""ingestion.queue.kafka_backend — Kafka implementation of MessageQueue.

For deployments exceeding 100k messages/sec (large enterprises with
10k+ devices polled at 1-second intervals), Kafka replaces Redis Streams.

The interface is identical to RedisStreamQueue — workers and gateway
don't need code changes. Switch via configuration:
    queue = KafkaQueue(bootstrap_servers="kafka:9092")
    # or:
    queue = RedisStreamQueue(url="redis://redis:6379/0")

Kafka advantages over Redis at scale:
  - Partitioned parallelism (one consumer per partition)
  - Longer retention (days vs. Redis eviction)
  - Higher throughput (1M+ msg/sec per broker)
  - Kafka Connect ecosystem for ETL pipelines
"""
from __future__ import annotations

import json
import time
import uuid
from typing import Any

from .base import Message, MessageQueue, QueueStats

# Check if aiokafka is available
try:
    from aiokafka import AIOKafkaProducer, AIOKafkaConsumer
    HAS_KAFKA = True
except ImportError:
    HAS_KAFKA = False


class KafkaQueue(MessageQueue):
    """Kafka-backed message queue.

    Maps Redis Streams concepts to Kafka:
      - stream → topic
      - consumer group → consumer group (native Kafka)
      - XADD → producer.send()
      - XREADGROUP > → consumer.getmany()
      - XACK → commit offset
      - PEL reclaim → seek to earliest uncommitted offset

    Usage:
        q = KafkaQueue(bootstrap_servers="kafka:9092")
        await q.start()
        await q.create_stream("metrics_pending")  # creates topic
        msg_id = await q.publish("metrics_pending", {"device": "sw1", "value": 42})
        msgs = await q.consume("metrics_pending", group="pollers", consumer="worker-1")
        await q.ack("metrics_pending", "pollers", [m.id for m in msgs])
        await q.stop()
    """

    def __init__(
        self,
        bootstrap_servers: str = "localhost:9092",
        topic_prefix: str = "soc_",
        retention_ms: int = 7 * 24 * 3600 * 1000,  # 7 days
    ):
        self._bootstrap_servers = bootstrap_servers
        self._topic_prefix = topic_prefix
        self._retention_ms = retention_ms
        self._producer: Any = None
        self._consumers: dict[str, Any] = {}  # (topic, group, consumer) → consumer instance

    def _topic_name(self, stream: str) -> str:
        """Map stream name to Kafka topic name."""
        return f"{self._topic_prefix}{stream}"

    async def start(self) -> None:
        if not HAS_KAFKA:
            raise RuntimeError(
                "aiokafka not installed. Install with: pip install aiokafka"
            )
        self._producer = AIOKafkaProducer(
            bootstrap_servers=self._bootstrap_servers,
            value_serializer=lambda v: json.dumps(v).encode(),
            key_serializer=lambda k: k.encode() if k else None,
            acks="all",  # wait for all ISR replicas
            enable_idempotence=True,  # exactly-once within a partition
        )
        await self._producer.start()

    async def stop(self) -> None:
        if self._producer is not None:
            await self._producer.stop()
            self._producer = None
        for consumer in self._consumers.values():
            await consumer.stop()
        self._consumers.clear()

    async def publish(self, stream: str, payload: dict[str, Any]) -> str:
        if self._producer is None:
            raise RuntimeError("Queue not started")
        topic = self._topic_name(stream)
        msg_key = str(uuid.uuid4())
        future = await self._producer.send(
            topic=topic,
            value=payload,
            key=msg_key,
        )
        # Wait for the send to complete to get the offset
        metadata = await future
        msg_id = f"{metadata.partition}:{metadata.offset}"
        return msg_id

    async def publish_batch(self, stream: str, payloads: list[dict[str, Any]]) -> list[str]:
        if self._producer is None:
            raise RuntimeError("Queue not started")
        topic = self._topic_name(stream)
        futures = []
        for payload in payloads:
            msg_key = str(uuid.uuid4())
            future = await self._producer.send(
                topic=topic,
                value=payload,
                key=msg_key,
            )
            futures.append(future)
        # Wait for all sends to complete
        msg_ids = []
        for future in futures:
            metadata = await future
            msg_ids.append(f"{metadata.partition}:{metadata.offset}")
        return msg_ids

    async def consume(
        self, stream: str, group: str, consumer: str, count: int = 100, block_ms: int = 5000
    ) -> list[Message]:
        if not HAS_KAFKA:
            return []
        topic = self._topic_name(stream)
        consumer_key = f"{topic}:{group}:{consumer}"

        # Reuse an existing consumer or create a new one
        if consumer_key not in self._consumers:
            self._consumers[consumer_key] = AIOKafkaConsumer(
                topic,
                bootstrap_servers=self._bootstrap_servers,
                group_id=group,
                consumer_id=consumer,
                value_deserializer=lambda v: json.loads(v.decode()),
                key_deserializer=lambda k: k.decode() if k else None,
                auto_offset_reset="earliest",
                enable_auto_commit=False,  # manual commit = explicit ack
                max_poll_records=count,
            )
            await self._consumers[consumer_key].start()

        kafka_consumer = self._consumers[consumer_key]
        messages: list[Message] = []
        try:
            # Poll with timeout (block_ms converted to seconds)
            record_set = await kafka_consumer.getmany(
                timeout_ms=block_ms,
                max_records=count,
            )
            for _topic_partition, records in record_set.items():
                for record in records:
                    msg = Message(
                        id=f"{record.partition}:{record.offset}",
                        stream=stream,
                        payload=record.value if isinstance(record.value, dict) else {},
                        delivered_at=record.timestamp / 1000.0 if record.timestamp else time.time(),
                    )
                    msg.consumer = consumer
                    messages.append(msg)
        except Exception:
            pass
        return messages

    async def ack(self, stream: str, group: str, message_ids: list[str]) -> int:
        """Acknowledge messages by committing the consumer offset.

        In Kafka, acknowledgment is per-partition (not per-message). We commit
        the highest offset seen across all messages in the batch.
        """
        consumer_key = f"{self._topic_name(stream)}:{group}:{self._find_consumer_name(group)}"
        kafka_consumer = self._consumers.get(consumer_key)
        if kafka_consumer is None:
            return 0
        try:
            await kafka_consumer.commit()
            return len(message_ids)
        except Exception:
            return 0

    def _find_consumer_name(self, group: str) -> str:
        """Find the consumer name for a given group."""
        for key in self._consumers:
            if f":{group}:" in key:
                parts = key.split(":")
                if len(parts) >= 3:
                    return parts[2]
        return "default"

    async def reclaim_pending(
        self, stream: str, group: str, consumer: str, idle_ms: int = 60_000
    ) -> list[Message]:
        """In Kafka, uncommitted messages are automatically redelivered on the next poll.

        This is handled by the consumer group rebalance protocol — no explicit
        reclaim needed. If a consumer crashes, Kafka rebalances and assigns its
        partitions to a healthy consumer, which starts from the last committed offset.
        """
        # In Kafka, we don't need explicit reclaim — just consume again
        return await self.consume(stream, group, consumer, count=100, block_ms=1000)

    async def stats(self, stream: str, group: str | None = None) -> QueueStats:
        """Get topic stats. Requires Kafka AdminClient for full accuracy."""
        # Without AdminClient, we return basic stats
        return QueueStats(
            stream=stream,
            pending_count=0,  # would need AdminClient to get lag
            consumer_groups=len(self._consumers),
            total_messages=0,  # would need AdminClient
            last_message_at=None,
        )

    async def create_stream(self, stream: str) -> None:
        """Create a Kafka topic with retention config."""
        if not HAS_KAFKA:
            return
        topic = self._topic_name(stream)
        # In Kafka, topics are auto-created on first publish if auto.create.topics.enable=true
        # For explicit creation with retention, use AdminClient:
        try:
            from aiokafka.admin import AIOKafkaAdminClient
            from kafka.admin import NewTopic
            from kafka.errors import TopicAlreadyExistsError

            admin = AIOKafkaAdminClient(bootstrap_servers=self._bootstrap_servers)
            await admin.start()
            try:
                new_topic = NewTopic(
                    name=topic,
                    num_partitions=6,  # 6 partitions for parallelism
                    replication_factor=1,  # set to 3 in production
                    topic_configs={
                        "retention.ms": str(self._retention_ms),
                        "compression.type": "snappy",
                    },
                )
                await admin.create_topics([new_topic])
            except TopicAlreadyExistsError:
                pass  # topic already exists — OK
            finally:
                await admin.close()
        except Exception:
            pass  # topic auto-creation will handle it

    async def health(self) -> bool:
        """Check if Kafka is reachable."""
        if self._producer is None:
            return False
        try:
            # Try to get cluster metadata
            from aiokafka.admin import AIOKafkaAdminClient
            admin = AIOKafkaAdminClient(bootstrap_servers=self._bootstrap_servers)
            await admin.start()
            await admin.close()
            return True
        except Exception:
            return False


def create_queue(backend: str = "redis", **kwargs) -> MessageQueue:
    """Factory function to create the appropriate queue backend.

    Usage:
        # In configuration:
        queue = create_queue(
            backend=os.environ.get("QUEUE_BACKEND", "redis"),
            url=os.environ.get("REDIS_URL", "redis://redis:6379/0"),
            bootstrap_servers=os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092"),
        )
    """
    if backend == "kafka":
        return KafkaQueue(bootstrap_servers=kwargs.get("bootstrap_servers", "localhost:9092"))
    else:
        from .redis_queue import RedisStreamQueue
        return RedisStreamQueue(url=kwargs.get("url", "redis://localhost:6379/0"))
