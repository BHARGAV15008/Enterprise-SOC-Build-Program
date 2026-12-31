"""tests.unit.test_governance_tenancy — Multi-tenancy + data isolation tests."""
from __future__ import annotations

import pytest

from governance.tenancy.manager import TenantManager, Tenant, TenantContext
from governance.tenancy.middleware import get_tenant_context


class TestTenantManager:
    @pytest.fixture
    def mgr(self):
        return TenantManager()

    def test_create_tenant_returns_tenant(self, mgr):
        tenant = mgr.create_tenant(name="HSb HQ", tenant_type="site")
        assert isinstance(tenant, Tenant)
        assert tenant.name == "HSb HQ"
        assert tenant.tenant_type == "site"
        assert tenant.status == "active"
        assert tenant.tenant_id.startswith("site-")

    def test_create_organization_tenant(self, mgr):
        tenant = mgr.create_tenant(name="Customer A", tenant_type="organization")
        assert tenant.tenant_id.startswith("org")  # "orga-" prefix from tenant_type[:4]
        assert tenant.tenant_type == "organization"

    def test_create_hierarchical_tenant(self, mgr):
        """A site can be a child of an organization."""
        org = mgr.create_tenant(name="Acme Corp", tenant_type="organization")
        site = mgr.create_tenant(
            name="Acme HQ", tenant_type="site",
            parent_tenant_id=org.tenant_id,
        )
        assert site.parent_tenant_id == org.tenant_id
        descendants = mgr.get_descendants(org.tenant_id)
        assert site.tenant_id in descendants

    def test_create_tenant_with_invalid_parent_raises(self, mgr):
        with pytest.raises(ValueError):
            mgr.create_tenant(name="Orphan", parent_tenant_id="nonexistent")

    def test_get_tenant(self, mgr):
        tenant = mgr.create_tenant(name="Test")
        fetched = mgr.get_tenant(tenant.tenant_id)
        assert fetched is not None
        assert fetched.tenant_id == tenant.tenant_id

    def test_get_nonexistent_tenant_returns_none(self, mgr):
        assert mgr.get_tenant("nonexistent") is None

    def test_list_tenants_by_type(self, mgr):
        mgr.create_tenant(name="Org 1", tenant_type="organization")
        mgr.create_tenant(name="Site 1", tenant_type="site")
        orgs = mgr.list_tenants(tenant_type="organization")
        sites = mgr.list_tenants(tenant_type="site")
        assert len(orgs) == 1
        assert len(sites) == 1

    def test_suspend_tenant(self, mgr):
        tenant = mgr.create_tenant(name="To Suspend")
        success = mgr.suspend_tenant(tenant.tenant_id)
        assert success is True
        assert mgr.get_tenant(tenant.tenant_id).status == "suspended"

    def test_delete_tenant_soft_delete(self, mgr):
        tenant = mgr.create_tenant(name="To Delete")
        success = mgr.delete_tenant(tenant.tenant_id)
        assert success is True
        # Soft delete — tenant still exists but marked deleted
        assert mgr.get_tenant(tenant.tenant_id).status == "deleted"

    def test_get_accessible_tenants_for_regular_user(self, mgr):
        org = mgr.create_tenant(name="Org", tenant_type="organization")
        site1 = mgr.create_tenant(name="Site1", tenant_type="site", parent_tenant_id=org.tenant_id)
        site2 = mgr.create_tenant(name="Site2", tenant_type="site", parent_tenant_id=org.tenant_id)
        ctx = TenantContext(tenant_id=org.tenant_id)
        accessible = mgr.get_accessible_tenants(ctx)
        assert org.tenant_id in accessible
        assert site1.tenant_id in accessible
        assert site2.tenant_id in accessible

    def test_get_accessible_tenants_for_super_admin(self, mgr):
        mgr.create_tenant(name="Org A")
        mgr.create_tenant(name="Org B")
        ctx = TenantContext(tenant_id="any", is_super_admin=True)
        accessible = mgr.get_accessible_tenants(ctx)
        assert len(accessible) == 2  # sees all tenants


class TestTenantContext:
    def test_can_access_own_tenant(self):
        ctx = TenantContext(tenant_id="org-a")
        assert ctx.can_access_tenant("org-a") is True

    def test_cannot_access_other_tenant(self):
        ctx = TenantContext(tenant_id="org-a")
        assert ctx.can_access_tenant("org-b") is False

    def test_super_admin_can_access_any(self):
        ctx = TenantContext(tenant_id="org-a", is_super_admin=True)
        assert ctx.can_access_tenant("org-b") is True

    def test_can_access_sub_site(self):
        ctx = TenantContext(tenant_id="org-a", site_ids=["site-1", "site-2"])
        assert ctx.can_access_tenant("site-1") is True
        assert ctx.can_access_tenant("site-3") is False


class TestQueryScoping:
    @pytest.fixture
    def mgr_with_tenants(self):
        mgr = TenantManager()
        org = mgr.create_tenant(name="Acme", tenant_type="organization")
        site = mgr.create_tenant(name="Acme HQ", tenant_type="site", parent_tenant_id=org.tenant_id)
        return mgr, org, site

    def test_scope_query_adds_where_clause(self, mgr_with_tenants):
        mgr, org, _ = mgr_with_tenants
        ctx = TenantContext(tenant_id=org.tenant_id)
        scoped = mgr.scope_query("SELECT * FROM devices", ctx)
        assert "WHERE" in scoped.upper()
        assert org.tenant_id in scoped

    def test_scope_query_with_existing_where(self, mgr_with_tenants):
        mgr, org, _ = mgr_with_tenants
        ctx = TenantContext(tenant_id=org.tenant_id)
        scoped = mgr.scope_query("SELECT * FROM devices WHERE status = 'up'", ctx)
        assert "AND" in scoped.upper()
        assert org.tenant_id in scoped

    def test_scope_query_for_super_admin_no_filter(self, mgr_with_tenants):
        mgr, org, _ = mgr_with_tenants
        ctx = TenantContext(tenant_id=org.tenant_id, is_super_admin=True)
        scoped = mgr.scope_query("SELECT * FROM devices", ctx)
        # Super admin — no WHERE clause added
        assert "WHERE" not in scoped.upper()

    def test_scope_query_includes_descendants(self, mgr_with_tenants):
        mgr, org, site = mgr_with_tenants
        ctx = TenantContext(tenant_id=org.tenant_id)
        scoped = mgr.scope_query("SELECT * FROM devices", ctx)
        # Should include both org + site in IN clause
        assert org.tenant_id in scoped
        assert site.tenant_id in scoped
        assert "IN" in scoped.upper()

    def test_validate_device_limit_unlimited(self, mgr_with_tenants):
        mgr, org, _ = mgr_with_tenants
        assert mgr.validate_device_limit(org.tenant_id, 10000) is True

    def test_validate_device_limit_enforced(self, mgr_with_tenants):
        mgr, org, _ = mgr_with_tenants
        org.max_devices = 5
        assert mgr.validate_device_limit(org.tenant_id, 4) is True
        assert mgr.validate_device_limit(org.tenant_id, 5) is False
