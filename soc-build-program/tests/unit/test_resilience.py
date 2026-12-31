"""tests/unit/test_resilience.py — Unit tests for circuit breaker, rate limiter, adaptive timeout."""
from __future__ import annotations

import asyncio
import time

import pytest

from ingestion.resilience import (
    AdaptiveTimeout,
    CircuitBreaker, CircuitBreakerOpenError, CircuitBreakerRegistry, CircuitState,
    TokenBucketRateLimiter, RateLimitExceeded,
)


# ─── Circuit breaker ────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_circuit_breaker_starts_closed():
    cb = CircuitBreaker("test-device")
    assert cb.state == CircuitState.CLOSED
    assert cb.failure_count == 0


@pytest.mark.asyncio
async def test_circuit_breaker_opens_after_threshold_failures():
    from ingestion.resilience.circuit_breaker import CircuitBreakerConfig
    cb = CircuitBreaker("test-device", config=CircuitBreakerConfig(failure_threshold=3, recovery_timeout=1.0))

    async def failing_call():
        raise RuntimeError("device unreachable")

    for i in range(3):
        with pytest.raises(RuntimeError):
            await cb.call(failing_call)

    # Now should be OPEN
    assert cb.state == CircuitState.OPEN
    assert cb.failure_count == 3


@pytest.mark.asyncio
async def test_circuit_breaker_fail_fast_when_open():
    from ingestion.resilience.circuit_breaker import CircuitBreakerConfig
    cb = CircuitBreaker("test-device", config=CircuitBreakerConfig(failure_threshold=2, recovery_timeout=60.0))

    async def failing_call():
        raise RuntimeError("device unreachable")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cb.call(failing_call)

    # Subsequent call should fail FAST with CircuitBreakerOpenError (not RuntimeError)
    with pytest.raises(CircuitBreakerOpenError) as exc_info:
        await cb.call(failing_call)
    assert "test-device" in str(exc_info.value)


@pytest.mark.asyncio
async def test_circuit_breaker_transitions_to_half_open_after_recovery_timeout():
    from ingestion.resilience.circuit_breaker import CircuitBreakerConfig
    cb = CircuitBreaker("test-device", config=CircuitBreakerConfig(failure_threshold=2, recovery_timeout=0.1))

    async def failing_call():
        raise RuntimeError("unreachable")

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cb.call(failing_call)
    assert cb.state == CircuitState.OPEN

    # Wait for recovery timeout
    await asyncio.sleep(0.15)

    # Next call should transition to HALF_OPEN (and execute)
    async def success_call():
        return "ok"
    result = await cb.call(success_call)
    # After success in half-open, should either stay HALF_OPEN or transition to CLOSED
    # (depending on success_threshold config)
    assert result == "ok"


@pytest.mark.asyncio
async def test_circuit_breaker_closes_after_success_threshold():
    from ingestion.resilience.circuit_breaker import CircuitBreakerConfig
    cb = CircuitBreaker("test", config=CircuitBreakerConfig(
        failure_threshold=2, recovery_timeout=0.1, success_threshold=1))

    async def fail():
        raise RuntimeError("nope")
    async def succeed():
        return "ok"

    for _ in range(2):
        with pytest.raises(RuntimeError):
            await cb.call(fail)
    assert cb.state == CircuitState.OPEN

    await asyncio.sleep(0.15)
    # First success in HALF_OPEN → transitions to CLOSED
    result = await cb.call(succeed)
    assert result == "ok"
    assert cb.state == CircuitState.CLOSED


@pytest.mark.asyncio
async def test_circuit_breaker_registry_returns_per_target_instances():
    registry = CircuitBreakerRegistry()
    cb1 = await registry.get("device-A")
    cb2 = await registry.get("device-A")
    cb3 = await registry.get("device-B")
    assert cb1 is cb2  # same instance per target
    assert cb1 is not cb3


@pytest.mark.asyncio
async def test_circuit_breaker_status_returns_dict():
    cb = CircuitBreaker("test-device")
    status = cb.status()
    assert status["target"] == "test-device"
    assert status["state"] == "closed"
    assert "failure_count" in status
    assert "config" in status


# ─── Rate limiter ──────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_rate_limiter_allows_first_request():
    rl = TokenBucketRateLimiter(per_key_capacity=10, per_key_rate=1, global_capacity=100, global_rate=10)
    await rl.acquire("client-1")  # should not raise


@pytest.mark.asyncio
async def test_rate_limiter_blocks_when_bucket_empty():
    rl = TokenBucketRateLimiter(per_key_capacity=2, per_key_rate=0.1, global_capacity=100, global_rate=10)
    # Consume all 2 tokens immediately
    await rl.acquire("client-1")
    await rl.acquire("client-1")
    # Third request should be rate-limited
    with pytest.raises(RateLimitExceeded) as exc_info:
        await rl.acquire("client-1")
    assert exc_info.value.retry_after > 0


@pytest.mark.asyncio
async def test_rate_limiter_refills_over_time():
    rl = TokenBucketRateLimiter(per_key_capacity=1, per_key_rate=10, global_capacity=1000, global_rate=1000)
    await rl.acquire("client-1")
    with pytest.raises(RateLimitExceeded):
        await rl.acquire("client-1")
    # Wait 0.2s — should refill at least 1 token (10/sec = 2 tokens in 0.2s)
    await asyncio.sleep(0.2)
    await rl.acquire("client-1")  # should succeed


@pytest.mark.asyncio
async def test_rate_limiter_global_limit_independent_of_per_key():
    rl = TokenBucketRateLimiter(per_key_capacity=100, per_key_rate=100, global_capacity=2, global_rate=1)
    # Two clients, each request — should consume 2 global tokens
    await rl.acquire("client-1")
    await rl.acquire("client-2")
    # Third request from any client should hit global limit
    with pytest.raises(RateLimitExceeded):
        await rl.acquire("client-3")


@pytest.mark.asyncio
async def test_rate_limiter_status():
    rl = TokenBucketRateLimiter(per_key_capacity=10, per_key_rate=1, global_capacity=100, global_rate=10)
    await rl.acquire("client-1")
    status = await rl.status()
    assert status["active_keys"] == 1
    assert status["global_tokens"] < 100  # one token consumed


# ─── Adaptive timeout ──────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_adaptive_timeout_starts_at_default():
    at = AdaptiveTimeout(min_timeout=1.0, max_timeout=60.0)
    assert await at.get() == 5.0  # default initial


@pytest.mark.asyncio
async def test_adaptive_timeout_recomputes_after_samples():
    at = AdaptiveTimeout(min_timeout=0.5, max_timeout=10.0, multiplier=2.0)
    # Record 10 fast successes
    for _ in range(10):
        await at.record_success(0.5)
    # p95 ≈ 0.5, new_timeout = 0.5 * 2 = 1.0
    new_timeout = await at.get()
    assert 0.5 <= new_timeout <= 2.0  # within reasonable bounds


@pytest.mark.asyncio
async def test_adaptive_timeout_increases_on_failure():
    at = AdaptiveTimeout(min_timeout=1.0, max_timeout=60.0)
    initial = await at.get()
    await at.record_failure()
    after_failure = await at.get()
    assert after_failure > initial  # should increase


def test_adaptive_timeout_status_returns_dict():
    at = AdaptiveTimeout()
    status = at.status()
    assert "current_timeout" in status
    assert "min_timeout" in status
    assert "max_timeout" in status
    assert "p50_latency" in status
    assert "p95_latency" in status
    assert "consecutive_timeouts" in status
