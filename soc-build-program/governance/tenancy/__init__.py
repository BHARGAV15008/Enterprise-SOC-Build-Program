"""governance.tenancy — Multi-tenant data isolation with strict site separation.

Each tenant (organization/client/site) gets a unique tenant_id. All data
tables carry a tenant_id column. API middleware enforces that every query
is scoped to the caller's tenant — cross-tenant data access is impossible
at the database level.
"""
from .manager import TenantManager, Tenant, TenantContext
from .middleware import TenantMiddleware, get_tenant_context

__all__ = [
    "TenantManager", "Tenant", "TenantContext",
    "TenantMiddleware", "get_tenant_context",
]
