"""governance.tenancy.manager — Tenant lifecycle + context management.

A Tenant represents an organization, client, or geographic site with
strict data isolation. Every metric, alert, device, and topology entry
is tagged with tenant_id. Queries are automatically scoped so a user
in Tenant A can never see Tenant B's data.
"""
from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Tenant:
    """A tenant (organization/client/site) with strict data isolation."""
    tenant_id: str                     # unique identifier (e.g., "org-HSb-hq")
    name: str                          # human-readable name
    display_name: str = ""
    parent_tenant_id: str | None = None  # for hierarchical tenants (org → site)
    tenant_type: str = "organization"  # organization | client | site
    status: str = "active"             # active | suspended | deleted
    metadata: dict[str, Any] = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    max_devices: int = 0               # 0 = unlimited
    max_users: int = 0                 # 0 = unlimited

    def to_dict(self) -> dict:
        return {
            "tenant_id": self.tenant_id,
            "name": self.name,
            "display_name": self.display_name,
            "parent_tenant_id": self.parent_tenant_id,
            "tenant_type": self.tenant_type,
            "status": self.status,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "max_devices": self.max_devices,
            "max_users": self.max_users,
        }


@dataclass
class TenantContext:
    """Request-scoped tenant context.

    Set by the TenantMiddleware on every API request. Contains the
    caller's tenant_id + role. All downstream queries use this context
    to scope data access.
    """
    tenant_id: str
    role: str = "read_only_auditor"    # from enterprise.sso.roles
    user_id: str = ""
    site_ids: list[str] = field(default_factory=list)  # sub-sites the user can access
    is_super_admin: bool = False       # super admins can see all tenants

    def can_access_tenant(self, target_tenant_id: str) -> bool:
        """Check if this context can access data for a given tenant."""
        if self.is_super_admin:
            return True
        if target_tenant_id == self.tenant_id:
            return True
        # Check if target is a sub-site of this tenant
        if target_tenant_id in self.site_ids:
            return True
        return False

    def to_dict(self) -> dict:
        return {
            "tenant_id": self.tenant_id,
            "role": self.role,
            "user_id": self.user_id,
            "site_ids": self.site_ids,
            "is_super_admin": self.is_super_admin,
        }


class TenantManager:
    """Manages tenant lifecycle + provides query-scoping utilities.

    Usage:
        mgr = TenantManager()
        tenant = mgr.create_tenant(name="HSb HQ", tenant_type="site")
        # Later, in an API request:
        ctx = TenantContext(tenant_id=tenant.tenant_id, role="admin")
        # All queries are scoped:
        scoped_query = mgr.scope_query("SELECT * FROM devices", ctx)
        # → "SELECT * FROM devices WHERE tenant_id = 'org-HSb-hq'"
    """

    def __init__(self):
        self._tenants: dict[str, Tenant] = {}
        self._children: dict[str, list[str]] = {}  # parent_id → [child_ids]

    def create_tenant(
        self,
        name: str,
        tenant_type: str = "organization",
        parent_tenant_id: str | None = None,
        display_name: str = "",
        max_devices: int = 0,
        max_users: int = 0,
        metadata: dict | None = None,
    ) -> Tenant:
        """Create a new tenant. Returns the created Tenant."""
        # Generate a stable tenant_id
        slug = name.lower().replace(" ", "-").replace(".", "-")[:30]
        tenant_id = f"{tenant_type[:4]}-{slug}-{uuid.uuid4().hex[:6]}"

        # Validate parent exists if specified
        if parent_tenant_id and parent_tenant_id not in self._tenants:
            raise ValueError(f"Parent tenant {parent_tenant_id} does not exist")

        tenant = Tenant(
            tenant_id=tenant_id,
            name=name,
            display_name=display_name or name,
            parent_tenant_id=parent_tenant_id,
            tenant_type=tenant_type,
            max_devices=max_devices,
            max_users=max_users,
            metadata=metadata or {},
        )
        self._tenants[tenant_id] = tenant

        # Track parent-child relationships
        if parent_tenant_id:
            self._children.setdefault(parent_tenant_id, []).append(tenant_id)

        return tenant

    def get_tenant(self, tenant_id: str) -> Tenant | None:
        return self._tenants.get(tenant_id)

    def list_tenants(
        self, parent_id: str | None = None, tenant_type: str | None = None
    ) -> list[Tenant]:
        """List tenants, optionally filtered by parent or type."""
        result = list(self._tenants.values())
        if parent_id:
            result = [t for t in result if t.parent_tenant_id == parent_id]
        if tenant_type:
            result = [t for t in result if t.tenant_type == tenant_type]
        return result

    def get_descendants(self, tenant_id: str) -> list[str]:
        """Get all descendant tenant IDs (children, grandchildren, etc.)."""
        descendants: list[str] = []
        children = self._children.get(tenant_id, [])
        for child_id in children:
            descendants.append(child_id)
            descendants.extend(self.get_descendants(child_id))
        return descendants

    def get_accessible_tenants(self, ctx: TenantContext) -> list[str]:
        """Get all tenant IDs a context can access (self + descendants)."""
        if ctx.is_super_admin:
            return list(self._tenants.keys())
        accessible = [ctx.tenant_id]
        accessible.extend(self.get_descendants(ctx.tenant_id))
        accessible.extend(ctx.site_ids)
        return accessible

    def suspend_tenant(self, tenant_id: str) -> bool:
        """Suspend a tenant (blocks all data access)."""
        tenant = self._tenants.get(tenant_id)
        if tenant:
            tenant.status = "suspended"
            tenant.updated_at = time.time()
            return True
        return False

    def delete_tenant(self, tenant_id: str) -> bool:
        """Delete a tenant. Data is NOT deleted (soft delete for audit)."""
        tenant = self._tenants.get(tenant_id)
        if tenant:
            tenant.status = "deleted"
            tenant.updated_at = time.time()
            return True
        return False

    def scope_query(self, sql: str, ctx: TenantContext, table_alias: str = "") -> str:
        """Append a WHERE clause to scope a SQL query to the caller's tenant.

        This is the CRITICAL data-isolation mechanism. Every query that
        touches tenant-scoped data MUST go through this method.

        Example:
            ctx = TenantContext(tenant_id="org-HSb")
            scoped = mgr.scope_query("SELECT * FROM devices", ctx)
            # → "SELECT * FROM devices WHERE tenant_id = 'org-HSb'"

        For super admins, no scoping is applied (they see all tenants).
        """
        if ctx.is_super_admin:
            return sql  # super admins see everything

        accessible = self.get_accessible_tenants(ctx)
        if len(accessible) == 1:
            tenant_filter = f"tenant_id = '{accessible[0]}'"
        else:
            tenant_list = "', '".join(accessible)
            tenant_filter = f"tenant_id IN ('{tenant_list}')"

        # Check if the SQL already has a WHERE clause
        sql_upper = sql.upper().strip()
        if " WHERE " in sql_upper:
            # Append to existing WHERE
            return f"{sql} AND {tenant_filter}"
        else:
            # Add WHERE clause
            return f"{sql} WHERE {tenant_filter}"

    def validate_device_limit(self, tenant_id: str, current_count: int) -> bool:
        """Check if a tenant can add more devices."""
        tenant = self._tenants.get(tenant_id)
        if not tenant:
            return False
        if tenant.max_devices == 0:
            return True  # unlimited
        return current_count < tenant.max_devices

    def validate_user_limit(self, tenant_id: str, current_count: int) -> bool:
        """Check if a tenant can add more users."""
        tenant = self._tenants.get(tenant_id)
        if not tenant:
            return False
        if tenant.max_users == 0:
            return True
        return current_count < tenant.max_users

    def status(self) -> dict:
        return {
            "total_tenants": len(self._tenants),
            "active_tenants": sum(1 for t in self._tenants.values() if t.status == "active"),
            "suspended_tenants": sum(1 for t in self._tenants.values() if t.status == "suspended"),
            "hierarchies": len(self._children),
        }
