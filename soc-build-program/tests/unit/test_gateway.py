"""tests/unit/test_gateway.py — Integration tests for the FastAPI ingestion gateway."""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from ingestion.gateway.main import create_app
from ingestion.gateway.auth import issue_token, verify_token, JWTAuthError
from ingestion.queue import RedisStreamQueue
from ingestion.resilience import (
    CircuitBreakerRegistry, TokenBucketRateLimiter,
)


@pytest_asyncio.fixture
async def app_with_fakes():
    """Create a FastAPI app with fakeredis queue + in-memory rate limiter."""
    # Patch redis.from_url
    import redis.asyncio as real_aioredis
    from fakeredis import aioredis as fake_aioredis
    original_from_url = real_aioredis.from_url
    fake_client = fake_aioredis.FakeRedis(decode_responses=True)
    real_aioredis.from_url = lambda *args, **kwargs: fake_client

    queue = RedisStreamQueue(url="redis://fake/0")
    # Start the queue BEFORE creating the app (since ASGITransport doesn't trigger lifespan)
    await queue.start()
    # Pre-create the streams
    for stream_name in ["metrics_pending", "flows_pending", "syslog_pending"]:
        await queue.create_stream(stream_name)

    app = create_app(
        queue=queue,
        rate_limiter=TokenBucketRateLimiter(per_key_capacity=100, per_key_rate=50, global_capacity=1000, global_rate=500),
        circuit_registry=CircuitBreakerRegistry(),
        signing_key="test-signing-key",
        enrollment_tokens={"test-enrollment-token"},
    )
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, app
    await queue.stop()
    real_aioredis.from_url = original_from_url


@pytest.mark.asyncio
async def test_health_endpoint(app_with_fakes):
    client, _ = app_with_fakes
    resp = await client.get("/v1/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert "timestamp" in data


@pytest.mark.asyncio
async def test_register_probe_returns_jwt(app_with_fakes):
    client, _ = app_with_fakes
    resp = await client.post("/v1/probe/register", json={
        "probe_id": "probe-test-1",
        "site_id": "test-site",
        "enrollment_token": "test-enrollment-token",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["expires_in"] == 3600

    # Verify the JWT is valid
    claims = verify_token(data["access_token"], signing_key="test-signing-key")
    assert claims.sub == "probe-test-1"
    assert claims.site_id == "test-site"
    assert "ingest:metrics" in claims.scope


@pytest.mark.asyncio
async def test_register_probe_rejects_invalid_token(app_with_fakes):
    client, _ = app_with_fakes
    resp = await client.post("/v1/probe/register", json={
        "probe_id": "p1", "site_id": "s1", "enrollment_token": "WRONG-TOKEN",
    })
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_ingest_metrics_requires_auth(app_with_fakes):
    client, _ = app_with_fakes
    resp = await client.post("/v1/ingest/metrics", json={
        "probe_id": "p1", "site_id": "s1", "batch": [{"x": 1}],
    })
    assert resp.status_code == 422  # missing Authorization header


@pytest.mark.asyncio
async def test_ingest_metrics_with_valid_jwt(app_with_fakes):
    client, _ = app_with_fakes
    # Get JWT
    token = issue_token(probe_id="p1", site_id="s1", signing_key="test-signing-key")
    # Push metrics
    resp = await client.post(
        "/v1/ingest/metrics",
        json={
            "probe_id": "p1",
            "site_id": "s1",
            "batch": [
                {"time": "2026-11-18T10:00:00Z", "device_id": "sw1", "site_id": "s1",
                 "metric_name": "interface.eth0.in.bytes", "metric_type": "counter",
                 "value": 12345, "labels": {"ifIndex": 1}},
                {"time": "2026-11-18T10:00:01Z", "device_id": "sw1", "site_id": "s1",
                 "metric_name": "interface.eth0.in.bytes", "metric_type": "counter",
                 "value": 12346, "labels": {"ifIndex": 1}},
            ],
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 202
    data = resp.json()
    assert data["accepted"] == 2
    assert data["stream"] == "metrics_pending"


@pytest.mark.asyncio
async def test_ingest_metrics_rejects_expired_token(app_with_fakes):
    client, _ = app_with_fakes
    # Issue with TTL=0 — already expired
    token = issue_token(probe_id="p1", site_id="s1", signing_key="test-signing-key", ttl=-1)
    resp = await client.post(
        "/v1/ingest/metrics",
        json={"probe_id": "p1", "site_id": "s1", "batch": [{"x": 1}]},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_ingest_metrics_rejects_batch_over_max(app_with_fakes):
    client, _ = app_with_fakes
    token = issue_token(probe_id="p1", site_id="s1", signing_key="test-signing-key")
    # Batch of 5001 (max is 5000)
    big_batch = [{"x": i} for i in range(5001)]
    resp = await client.post(
        "/v1/ingest/metrics",
        json={"probe_id": "p1", "site_id": "s1", "batch": big_batch},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 422  # Pydantic validation error


@pytest.mark.asyncio
async def test_stats_endpoint(app_with_fakes):
    client, _ = app_with_fakes
    # Push some data first
    token = issue_token(probe_id="p1", site_id="s1", signing_key="test-signing-key")
    await client.post(
        "/v1/ingest/metrics",
        json={"probe_id": "p1", "site_id": "s1", "batch": [{"x": 1}]},
        headers={"Authorization": f"Bearer {token}"},
    )
    resp = await client.get("/v1/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data["requests_total"] >= 1
    assert "rate_limiter" in data
    assert "circuit_breakers" in data
    assert "queues" in data
