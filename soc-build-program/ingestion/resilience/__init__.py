"""
ingestion/resilience/__init__.py — Resilience patterns for the ingestion pipeline.

Exports:
  - CircuitBreaker (closed → open → half-open)
  - CircuitBreakerRegistry (per-target breakers with lookup)
  - TokenBucketRateLimiter (per-key + global)
  - AdaptiveTimeout (tracks rolling p95 latency)
  - ConnectionPool (asyncpg + aiohttp wrappers)
"""
from .circuit_breaker import CircuitBreaker, CircuitBreakerOpenError, CircuitState, CircuitBreakerRegistry
from .rate_limiter import TokenBucketRateLimiter, RateLimitExceeded
from .timeouts import AdaptiveTimeout
from .connection_pool import PostgresPool, HTTPClientPool

__all__ = [
    "CircuitBreaker", "CircuitBreakerOpenError", "CircuitState", "CircuitBreakerRegistry",
    "TokenBucketRateLimiter", "RateLimitExceeded",
    "AdaptiveTimeout",
    "PostgresPool", "HTTPClientPool",
]
