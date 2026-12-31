"""governance.tenancy.middleware — FastAPI middleware for tenant scoping.

Extracts tenant_id from the JWT claims (or API key) on every request,
creates a TenantContext, and makes it available to all downstream
handlers via request.state.tenant_context.

Every API endpoint that touches tenant-scoped data MUST use this context
to scope its queries. The TenantManager.scope_query() method enforces this.
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from .manager import TenantManager, TenantContext


# Endpoints that don't require tenant context (auth + health)
EXEMPT_PATHS = {
    "/v1/health", "/v1/auth/saml/metadata", "/v1/auth/ldap/bind",
    "/v1/auth/status", "/docs", "/openapi.json", "/redoc",
}


class TenantMiddleware(BaseHTTPMiddleware):
    """FastAPI middleware that enforces tenant scoping on every request.

    Extracts tenant_id from:
      1. JWT claims (preferred — set by the auth middleware)
      2. X-Tenant-ID header (for service-to-service calls)
      3. API key tenant mapping (for probe/collector auth)

    Sets request.state.tenant_context = TenantContext(...).

    If no tenant context can be determined and the path is not exempt,
    returns 403 Forbidden.
    """

    def __init__(self, app: FastAPI, tenant_manager: TenantManager):
        super().__init__(app)
        self._manager = tenant_manager

    async def dispatch(self, request: Request, call_next) -> Response:
        path = request.url.path

        # Skip tenant check for exempt paths
        if any(path.startswith(p) for p in EXEMPT_PATHS):
            return await call_next(request)

        # Try to extract tenant context
        ctx = self._extract_context(request)
        if ctx is None:
            # No tenant context — reject unless it's a public endpoint
            if not path.startswith("/v1/public/"):
                return Response(
                    content='{"detail": "Tenant context required. Provide a valid JWT or X-Tenant-ID header."}',
                    status_code=403,
                    media_type="application/json",
                )
            return await call_next(request)

        # Validate tenant exists and is active
        tenant = self._manager.get_tenant(ctx.tenant_id)
        if tenant is None:
            return Response(
                content=f'{{"detail": "Tenant {ctx.tenant_id} not found"}}',
                status_code=403,
                media_type="application/json",
            )
        if tenant.status != "active":
            return Response(
                content=f'{{"detail": "Tenant {ctx.tenant_id} is {tenant.status}"}}',
                status_code=403,
                media_type="application/json",
            )

        # Attach context to request state
        request.state.tenant_context = ctx

        response = await call_next(request)
        # Add tenant header to response for observability
        response.headers["X-Tenant-ID"] = ctx.tenant_id
        return response

    def _extract_context(self, request: Request) -> TenantContext | None:
        """Extract tenant context from the request.

        Priority:
          1. JWT claims (request.state.claims — set by auth middleware)
          2. X-Tenant-ID header (service-to-service)
          3. X-API-Key header (probe auth — mapped to tenant)
        """
        # Option 1: JWT claims (set by a prior auth middleware)
        claims = getattr(request.state, "claims", None)
        if claims and hasattr(claims, "tenant_id"):
            return TenantContext(
                tenant_id=claims.tenant_id,
                role=getattr(claims, "role", "read_only_auditor"),
                user_id=getattr(claims, "sub", ""),
                is_super_admin=getattr(claims, "is_super_admin", False),
            )

        # Option 2: X-Tenant-ID header
        tenant_id = request.headers.get("X-Tenant-ID")
        if tenant_id:
            role = request.headers.get("X-Role", "read_only_auditor")
            user_id = request.headers.get("X-User-ID", "")
            is_super_admin = request.headers.get("X-Super-Admin", "false").lower() == "true"
            return TenantContext(
                tenant_id=tenant_id,
                role=role,
                user_id=user_id,
                is_super_admin=is_super_admin,
            )

        # Option 3: API key (probe/collector auth — Phase 1 JWT has site_id)
        # This is handled by the ingestion gateway's existing auth
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            # The auth middleware should have populated request.state.claims
            # If not, fall through to None
            pass

        return None


def get_tenant_context(request: Request) -> TenantContext:
    """FastAPI dependency that extracts the tenant context from the request.

    Usage:
        @app.get("/v1/devices")
        async def list_devices(request: Request, ctx: TenantContext = Depends(get_tenant_context)):
            scoped_sql = tenant_mgr.scope_query("SELECT * FROM devices", ctx)
            return await db.fetch(scoped_sql)
    """
    ctx = getattr(request.state, "tenant_context", None)
    if ctx is None:
        raise HTTPException(403, "Tenant context not available")
    return ctx
