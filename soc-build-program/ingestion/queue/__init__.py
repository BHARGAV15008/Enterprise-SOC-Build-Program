"""ingestion.queue — Message queue abstraction for decoupling ingestion from processing."""
from .base import Message, MessageQueue, QueueStats
from .redis_queue import RedisStreamQueue

__all__ = ["Message", "MessageQueue", "QueueStats", "RedisStreamQueue"]
