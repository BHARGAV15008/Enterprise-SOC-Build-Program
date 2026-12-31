"""
ingestion/resilience/timeouts.py

Adaptive timeout that tracks rolling p95 latency and adjusts the timeout
dynamically. Prevents slow devices from blocking worker coroutines.
"""
from __future__ import annotations

import asyncio
import time
from collections import deque
from dataclasses import dataclass, field


@dataclass
class AdaptiveTimeout:
    """Adaptive timeout that adjusts based on rolling p95 latency.

    - Tracks the last `window_size` request latencies
    - Computes p95 latency
    - Sets timeout = max(min_timeout, min(max_timeout, p95 * multiplier))
    - If 3 consecutive timeouts occur, the circuit breaker should trip (caller's responsibility)

    Usage:
        timeout = AdaptiveTimeout(min_timeout=1.0, max_timeout=60.0, multiplier=2.0)
        try:
            async with asyncio.timeout(await timeout.get()):
                result = await snmp_get(device, oid)
            await timeout.record_success(duration)
        except asyncio.TimeoutError:
            await timeout.record_failure()
            raise
    """
    min_timeout: float = 1.0
    max_timeout: float = 60.0
    multiplier: float = 2.0
    window_size: int = 100
    _latencies: deque = field(default_factory=lambda: deque(maxlen=100))
    _consecutive_timeouts: int = 0
    _current_timeout: float = 5.0  # initial

    async def get(self) -> float:
        """Return the current timeout value."""
        return self._current_timeout

    async def record_success(self, duration: float) -> None:
        """Record a successful request's duration."""
        self._latencies.append(duration)
        self._consecutive_timeouts = 0
        await self._recompute()

    async def record_failure(self) -> None:
        """Record a timeout or failure."""
        self._consecutive_timeouts += 1
        # On timeout, immediately increase the timeout by 50%
        self._current_timeout = min(self._current_timeout * 1.5, self.max_timeout)

    async def _recompute(self) -> None:
        """Recompute the timeout based on p95 latency."""
        if len(self._latencies) < 10:
            return  # not enough data
        sorted_latencies = sorted(self._latencies)
        p95_idx = int(len(sorted_latencies) * 0.95)
        p95 = sorted_latencies[p95_idx]
        new_timeout = max(self.min_timeout, min(self.max_timeout, p95 * self.multiplier))
        self._current_timeout = new_timeout

    def status(self) -> dict:
        """Return current state for observability."""
        if self._latencies:
            sorted_latencies = sorted(self._latencies)
            p50 = sorted_latencies[len(sorted_latencies) // 2]
            p95 = sorted_latencies[int(len(sorted_latencies) * 0.95)]
            p99 = sorted_latencies[int(len(sorted_latencies) * 0.99)]
        else:
            p50 = p95 = p99 = None
        return {
            "current_timeout": self._current_timeout,
            "min_timeout": self.min_timeout,
            "max_timeout": self.max_timeout,
            "p50_latency": p50,
            "p95_latency": p95,
            "p99_latency": p99,
            "sample_count": len(self._latencies),
            "consecutive_timeouts": self._consecutive_timeouts,
        }
