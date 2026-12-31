"""
ingestion/gateway/main.py — FastAPI ingestion gateway.

Endpoints:
  POST /v1/probe/register        — exchange enrollment token for JWT
  POST /v1/ingest/metrics        — batch ingest network metrics (max 5000/batch)
  POST /v1/ingest/flows          — batch ingest flow records (max 10000/batch)
  POST /v1/ingest/syslog         — batch ingest syslog events (max 1000/batch)
  GET  /v1/health                — liveness probe
  GET  /v1/stats                 — queue + rate-limiter + circuit-breaker stats

All ingest endpoints require:
  - Authorization: Bearer <JWT> header
  - JSON body: {"batch": [...], "probe_id": "...", "site_id": "..."}
"""
from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from ..queue import MessageQueue, RedisStreamQueue
from ..resilience import (
    CircuitBreakerRegistry, TokenBucketRateLimiter, RateLimitExceeded,
)
from .auth import (
    DEFAULT_SIGNING_KEY, TokenClaims, check_scope, issue_token, verify_token,
)

# ─── Pydantic models ────────────────────────────────────────────────────────

class MetricBatch(BaseModel):
    probe_id: str = Field(..., description="Probe identifier")
    site_id: str = Field(..., description="Site this probe belongs to")
    batch: list[dict[str, Any]] = Field(..., max_length=5000)


class FlowBatch(BaseModel):
    probe_id: str = Field(..., description="Probe identifier")
    site_id: str = Field(..., description="Site this probe belongs to")
    batch: list[dict[str, Any]] = Field(..., max_length=10000)


class SyslogBatch(BaseModel):
    probe_id: str = Field(..., description="Probe identifier")
    site_id: str = Field(..., description="Site this probe belongs to")
    batch: list[dict[str, Any]] = Field(..., max_length=1000)


class ProbeRegister(BaseModel):
    probe_id: str = Field(..., description="Probe identifier (e.g., 'probe-hq-datacenter')")
    site_id: str = Field(..., description="Site this probe belongs to")
    enrollment_token: str = Field(..., description="One-time enrollment token (from Ansible Vault)")


# ─── App factory ────────────────────────────────────────────────────────────

def create_app(
    queue: MessageQueue | None = None,
    rate_limiter: TokenBucketRateLimiter | None = None,
    circuit_registry: CircuitBreakerRegistry | None = None,
    signing_key: str = DEFAULT_SIGNING_KEY,
    enrollment_tokens: set[str] | None = None,
) -> FastAPI:
    """Create a configured FastAPI app. Accepts injected dependencies for testing."""
    # Dependency injection — defaults are real implementations
    state_queue = queue or RedisStreamQueue(url=os.environ.get("REDIS_URL", "redis://localhost:6379/0"))
    state_rate_limiter = rate_limiter or TokenBucketRateLimiter(
        per_key_capacity=100, per_key_rate=10,
        global_capacity=10_000, global_rate=1_000,
    )
    state_circuit_registry = circuit_registry or CircuitBreakerRegistry()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Startup
        await state_queue.start()
        # Initialize streams
        for stream in ["metrics_pending", "flows_pending", "syslog_pending"]:
            try:
                await state_queue.create_stream(stream)
            except Exception:
                pass  # stream likely already exists
        yield
        # Shutdown
        await state_queue.stop()

    app = FastAPI(
        title="SOC Ingestion Gateway",
        description="Token-authenticated ingestion endpoint for network telemetry",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.queue = state_queue
    app.state.rate_limiter = state_rate_limiter
    app.state.circuit_registry = state_circuit_registry
    app.state.signing_key = signing_key
    app.state.enrollment_tokens = enrollment_tokens or {"HSb-enrollment-token-v1"}
    app.state.requests_total = 0
    app.state.requests_rejected = 0
    app.state.bytes_ingested = 0

    # ─── Auth dependency ────────────────────────────────────────────────────
    async def get_claims(authorization: str = Header(...)) -> TokenClaims:
        if not authorization.startswith("Bearer "):
            raise HTTPException(401, "Missing Bearer token")
        token = authorization[7:]
        try:
            return verify_token(token, signing_key=app.state.signing_key)
        except Exception as e:
            raise HTTPException(401, f"Invalid token: {e}")

    # ─── Rate limiter dependency ────────────────────────────────────────────
    async def check_rate_limit(request: Request) -> None:
        client_ip = request.client.host if request.client else "unknown"
        try:
            await app.state.rate_limiter.acquire(client_ip)
        except RateLimitExceeded as e:
            app.state.requests_rejected += 1
            raise HTTPException(
                429, detail=f"Rate limit exceeded; retry after {e.retry_after:.3f}s",
                headers={"Retry-After": f"{e.retry_after:.0f}"},
            )

    # ─── Routes ─────────────────────────────────────────────────────────────
    @app.get("/v1/health")
    async def health() -> dict:
        return {"status": "ok", "timestamp": time.time()}

    @app.post("/v1/probe/register")
    async def register_probe(req: ProbeRegister) -> dict:
        """Exchange an enrollment token for a signed JWT.

        The enrollment token is a one-time secret distributed via Ansible Vault.
        Once used, it's invalidated (single-use).
        """
        if req.enrollment_token not in app.state.enrollment_tokens:
            raise HTTPException(403, "Invalid enrollment token")
        # Issue JWT
        token = issue_token(
            probe_id=req.probe_id,
            site_id=req.site_id,
            signing_key=app.state.signing_key,
        )
        # Invalidate the enrollment token (single-use)
        app.state.enrollment_tokens.discard(req.enrollment_token)
        return {"access_token": token, "token_type": "bearer", "expires_in": 3600}

    @app.post("/v1/ingest/metrics", status_code=202)
    async def ingest_metrics(
        body: MetricBatch,
        claims: TokenClaims = Depends(get_claims),
        _rl: None = Depends(check_rate_limit),
    ) -> dict:
        check_scope(claims, "ingest:metrics")
        app.state.requests_total += 1
        app.state.bytes_ingested += len(body.batch)
        # Publish each metric as a queue message (batched XADD is more efficient;
        # for production we'd batch here too)
        ids = await app.state.queue.publish_batch(
            stream="metrics_pending",
            payloads=[
                {**m, "_probe_id": claims.sub, "_site_id": claims.site_id}
                for m in body.batch
            ],
        )
        return {"accepted": len(ids), "stream": "metrics_pending"}

    @app.post("/v1/ingest/flows", status_code=202)
    async def ingest_flows(
        body: FlowBatch,
        claims: TokenClaims = Depends(get_claims),
        _rl: None = Depends(check_rate_limit),
    ) -> dict:
        check_scope(claims, "ingest:flows")
        app.state.requests_total += 1
        app.state.bytes_ingested += len(body.batch)
        ids = await app.state.queue.publish_batch(
            stream="flows_pending",
            payloads=[
                {**f, "_probe_id": claims.sub, "_site_id": claims.site_id}
                for f in body.batch
            ],
        )
        return {"accepted": len(ids), "stream": "flows_pending"}

    @app.post("/v1/ingest/syslog", status_code=202)
    async def ingest_syslog(
        body: SyslogBatch,
        claims: TokenClaims = Depends(get_claims),
        _rl: None = Depends(check_rate_limit),
    ) -> dict:
        check_scope(claims, "ingest:syslog")
        app.state.requests_total += 1
        app.state.bytes_ingested += len(body.batch)
        ids = await app.state.queue.publish_batch(
            stream="syslog_pending",
            payloads=[
                {**s, "_probe_id": claims.sub, "_site_id": claims.site_id}
                for s in body.batch
            ],
        )
        return {"accepted": len(ids), "stream": "syslog_pending"}

    @app.get("/v1/stats")
    async def stats() -> dict:
        rate_status = await app.state.rate_limiter.status()
        cb_status = await app.state.circuit_registry.all_status()
        queue_status = {}
        for stream in ["metrics_pending", "flows_pending", "syslog_pending"]:
            try:
                queue_status[stream] = (await app.state.queue.stats(stream)).__dict__
            except Exception:
                queue_status[stream] = {"error": "stream not found"}
        return {
            "requests_total": app.state.requests_total,
            "requests_rejected": app.state.requests_rejected,
            "bytes_ingested": app.state.bytes_ingested,
            "rate_limiter": rate_status,
            "circuit_breakers": cb_status,
            "queues": queue_status,
        }

    return app


# Default app instance (for `uvicorn ingestion.gateway.main:app`)
app = create_app()
