"""
ingestion/resilience/rate_limiter.py

Token bucket rate limiter with per-key (e.g., per-IP) and global buckets.
Tokens refill continuously (not in per-second batches), so bursts up to the
bucket capacity are allowed while the sustained rate is enforced.
"""
from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field


class RateLimitExceeded(Exception):
    """Raised when a rate limit is exceeded."""

    def __init__(self, key: str, retry_after: float):
        self.key = key
        self.retry_after = retry_after
        super().__init__(
            f"Rate limit exceeded for '{key}'; retry after {retry_after:.3f}s"
        )


@dataclass
class _Bucket:
    capacity: float           # max tokens (burst size)
    refill_rate: float        # tokens per second (sustained rate)
    tokens: float = 0.0       # current token count
    last_refill: float = field(default_factory=time.monotonic)

    def refill(self, now: float) -> None:
        elapsed = now - self.last_refill
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now


@dataclass
class TokenBucketRateLimiter:
    """Per-key token bucket rate limiter.

    Usage:
        limiter = TokenBucketRateLimiter(
            per_key_capacity=100, per_key_rate=10,
            global_capacity=10_000, global_rate=1_000,
        )
        try:
            await limiter.acquire(client_ip)
        except RateLimitExceeded as e:
            return JSONResponse(429, {"retry_after": e.retry_after})
    """
    per_key_capacity: float = 100.0
    per_key_rate: float = 10.0
    global_capacity: float = 10_000.0
    global_rate: float = 1_000.0
    _buckets: dict[str, _Bucket] = field(default_factory=dict)
    _global: _Bucket = field(init=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    def __post_init__(self) -> None:
        self._global = _Bucket(
            capacity=self.global_capacity,
            refill_rate=self.global_rate,
            tokens=self.global_capacity,
        )

    async def acquire(self, key: str, tokens: float = 1.0) -> None:
        """Acquire `tokens` from the per-key and global buckets. Raises
        RateLimitExceeded if either bucket is empty."""
        async with self._lock:
            now = time.monotonic()
            # Refill global bucket
            self._global.refill(now)
            if self._global.tokens < tokens - 1e-9:  # small epsilon for FP precision
                deficit = tokens - self._global.tokens
                retry_after = deficit / self._global.refill_rate
                raise RateLimitExceeded(key=f"global:{key}", retry_after=retry_after)

            # Refill per-key bucket
            if key not in self._buckets:
                # Create new bucket — start with full capacity
                self._buckets[key] = _Bucket(
                    capacity=self.per_key_capacity,
                    refill_rate=self.per_key_rate,
                    tokens=self.per_key_capacity,
                )
            bucket = self._buckets[key]
            # Use max(now, bucket.last_refill) to avoid negative elapsed on new buckets
            effective_now = max(now, bucket.last_refill)
            bucket.refill(effective_now)
            if bucket.tokens < tokens - 1e-9:  # small epsilon for FP precision
                deficit = tokens - bucket.tokens
                retry_after = deficit / bucket.refill_rate
                raise RateLimitExceeded(key=key, retry_after=retry_after)

            # Both have capacity — deduct
            bucket.tokens -= tokens
            self._global.tokens -= tokens

    async def peek(self, key: str) -> dict:
        """Return current token counts (no deduction). For observability."""
        async with self._lock:
            now = time.monotonic()
            self._global.refill(now)
            bucket = self._buckets.get(key)
            if bucket:
                bucket.refill(now)
                return {
                    "key": key,
                    "per_key_tokens": bucket.tokens,
                    "per_key_capacity": bucket.capacity,
                    "global_tokens": self._global.tokens,
                    "global_capacity": self._global.capacity,
                }
            return {
                "key": key,
                "per_key_tokens": None,
                "per_key_capacity": self.per_key_capacity,
                "global_tokens": self._global.tokens,
                "global_capacity": self._global.capacity,
            }

    async def status(self) -> dict:
        """Return limiter-wide status."""
        async with self._lock:
            return {
                "active_keys": len(self._buckets),
                "global_tokens": self._global.tokens,
                "global_capacity": self._global.capacity,
                "global_refill_rate": self._global.refill_rate,
            }
