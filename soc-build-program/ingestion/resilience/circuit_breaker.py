"""
ingestion/resilience/circuit_breaker.py

Circuit breaker pattern for protecting against cascading failures when polling
unreachable network nodes. Each target device gets its own breaker instance.

States:
  CLOSED    → normal operation; failures increment counter
  OPEN      → fail-fast; no network call; recovery timer running
  HALF_OPEN → allow 1 probe; if success → CLOSED, if fail → OPEN
"""
from __future__ import annotations

import asyncio
import time
from collections import deque
from dataclasses import dataclass, field
from enum import Enum
from typing import Awaitable, Callable, Generic, TypeVar

T = TypeVar("T")


class CircuitState(str, Enum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitBreakerOpenError(Exception):
    """Raised when a call is attempted against an OPEN circuit."""

    def __init__(self, target: str, recovery_in_seconds: float):
        self.target = target
        self.recovery_in_seconds = recovery_in_seconds
        super().__init__(
            f"Circuit breaker OPEN for target '{target}'; "
            f"recovery in {recovery_in_seconds:.1f}s"
        )


@dataclass
class CircuitBreakerConfig:
    failure_threshold: int = 5           # consecutive failures → OPEN
    recovery_timeout: float = 60.0      # seconds in OPEN before HALF_OPEN
    half_open_max_calls: int = 1        # concurrent probes in HALF_OPEN
    success_threshold: int = 2          # successes in HALF_OPEN → CLOSED


@dataclass
class CircuitBreaker:
    """Per-target circuit breaker. Thread-safe via asyncio.Lock.

    Usage:
        cb = CircuitBreaker("core-switch-01")
        try:
            result = await cb.call(lambda: snmp_get("core-switch-01", "ifInOctets.1"))
        except CircuitBreakerOpenError:
            # Skip this poll cycle; device is known unreachable
            return None
    """
    target: str
    config: CircuitBreakerConfig = field(default_factory=CircuitBreakerConfig)
    state: CircuitState = CircuitState.CLOSED
    failure_count: int = 0
    success_count: int = 0
    last_failure_time: float = 0.0
    opened_at: float = 0.0
    half_open_calls: int = 0
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    async def call(self, fn: Callable[[], Awaitable[T]]) -> T:
        """Execute fn if the circuit allows; trip on failure."""
        async with self._lock:
            await self._transition_if_recovered()
            if self.state == CircuitState.OPEN:
                recovery_in = self.config.recovery_timeout - (time.monotonic() - self.opened_at)
                raise CircuitBreakerOpenError(self.target, max(recovery_in, 0.0))
            if self.state == CircuitState.HALF_OPEN and self.half_open_calls >= self.config.half_open_max_calls:
                raise CircuitBreakerOpenError(self.target, self.config.recovery_timeout)

        try:
            result = await fn()
        except Exception as exc:
            await self._on_failure()
            raise exc
        await self._on_success()
        return result

    async def _transition_if_recovered(self) -> None:
        """If OPEN and recovery_timeout has elapsed, transition to HALF_OPEN."""
        if self.state == CircuitState.OPEN:
            if time.monotonic() - self.opened_at >= self.config.recovery_timeout:
                self.state = CircuitState.HALF_OPEN
                self.half_open_calls = 0
                self.success_count = 0

    async def _on_success(self) -> None:
        async with self._lock:
            if self.state == CircuitState.HALF_OPEN:
                self.success_count += 1
                self.half_open_calls += 1
                if self.success_count >= self.config.success_threshold:
                    self.state = CircuitState.CLOSED
                    self.failure_count = 0
                    self.success_count = 0
            elif self.state == CircuitState.CLOSED:
                self.failure_count = 0  # reset on success

    async def _on_failure(self) -> None:
        async with self._lock:
            self.last_failure_time = time.monotonic()
            if self.state == CircuitState.HALF_OPEN:
                # Failed probe in half-open → back to open
                self.state = CircuitState.OPEN
                self.opened_at = time.monotonic()
                self.failure_count = 0
            else:
                self.failure_count += 1
                if self.failure_count >= self.config.failure_threshold:
                    self.state = CircuitState.OPEN
                    self.opened_at = time.monotonic()

    def status(self) -> dict:
        """Return current breaker state for observability."""
        return {
            "target": self.target,
            "state": self.state.value,
            "failure_count": self.failure_count,
            "success_count": self.success_count,
            "opened_at": self.opened_at,
            "config": {
                "failure_threshold": self.config.failure_threshold,
                "recovery_timeout": self.config.recovery_timeout,
            },
        }


class CircuitBreakerRegistry:
    """Registry of per-target circuit breakers. Used by workers to look up the
    breaker for a specific device without re-instantiating it each cycle."""

    def __init__(self, default_config: CircuitBreakerConfig | None = None):
        self._breakers: dict[str, CircuitBreaker] = {}
        self._default_config = default_config or CircuitBreakerConfig()
        self._lock = asyncio.Lock()

    async def get(self, target: str) -> CircuitBreaker:
        async with self._lock:
            if target not in self._breakers:
                self._breakers[target] = CircuitBreaker(target=target, config=self._default_config)
            return self._breakers[target]

    async def all_status(self) -> list[dict]:
        async with self._lock:
            return [cb.status() for cb in self._breakers.values()]
