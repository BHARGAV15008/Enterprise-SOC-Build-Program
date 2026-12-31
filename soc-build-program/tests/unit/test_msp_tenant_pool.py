"""tests.unit.test_msp_tenant_pool — Per-tenant worker pool tests."""
from __future__ import annotations

import pytest

from governance.msp.tenant_pool import TenantPoolManager, TenantPool, PoolStatus


class TestTenantPoolManager:
    @pytest.fixture
    def mgr(self):
        return TenantPoolManager()

    def test_create_pool(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-acme", worker_count=3)
        assert isinstance(pool, TenantPool)
        assert pool.tenant_id == "orga-acme"
        assert pool.worker_count == 3
        assert pool.status == PoolStatus.RUNNING
        assert len(pool.workers) == 3
        assert pool.es_index_prefix.startswith("wazuh-alerts-")

    def test_create_duplicate_pool_raises(self, mgr):
        mgr.create_pool(tenant_id="orga-acme")
        with pytest.raises(ValueError):
            mgr.create_pool(tenant_id="orga-acme")

    def test_get_pool(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-test")
        fetched = mgr.get_pool(pool.pool_id)
        assert fetched is not None
        assert fetched.tenant_id == "orga-test"

    def test_get_pool_for_tenant(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-lookup")
        fetched = mgr.get_pool_for_tenant("orga-lookup")
        assert fetched is not None
        assert fetched.pool_id == pool.pool_id

    def test_get_nonexistent_pool_returns_none(self, mgr):
        assert mgr.get_pool("nonexistent") is None
        assert mgr.get_pool_for_tenant("nonexistent") is None

    def test_scale_pool_up(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-scale", worker_count=2, max_workers=10)
        success = mgr.scale_pool(pool.pool_id, target_workers=5)
        assert success is True
        updated = mgr.get_pool(pool.pool_id)
        assert updated.worker_count == 5
        assert len(updated.workers) == 5

    def test_scale_pool_down(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-scale", worker_count=5, min_workers=1)
        success = mgr.scale_pool(pool.pool_id, target_workers=2)
        assert success is True
        updated = mgr.get_pool(pool.pool_id)
        assert updated.worker_count == 2

    def test_scale_respects_max(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-max", worker_count=2, max_workers=5)
        mgr.scale_pool(pool.pool_id, target_workers=100)
        updated = mgr.get_pool(pool.pool_id)
        assert updated.worker_count == 5  # capped at max

    def test_scale_respects_min(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-min", worker_count=3, min_workers=2)
        mgr.scale_pool(pool.pool_id, target_workers=0)
        updated = mgr.get_pool(pool.pool_id)
        assert updated.worker_count == 2  # floored at min

    def test_stop_pool(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-stop")
        success = mgr.stop_pool(pool.pool_id)
        assert success is True
        assert mgr.get_pool(pool.pool_id).status == PoolStatus.STOPPED
        assert len(mgr.get_pool(pool.pool_id).workers) == 0

    def test_start_stopped_pool(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-restart")
        mgr.stop_pool(pool.pool_id)
        success = mgr.start_pool(pool.pool_id)
        assert success is True
        assert mgr.get_pool(pool.pool_id).status == PoolStatus.RUNNING

    def test_delete_pool(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-delete")
        success = mgr.delete_pool(pool.pool_id)
        assert success is True
        assert mgr.get_pool(pool.pool_id) is None
        assert mgr.get_pool_for_tenant("orga-delete") is None

    def test_list_pools(self, mgr):
        mgr.create_pool(tenant_id="orga-a")
        mgr.create_pool(tenant_id="orga-b")
        pools = mgr.list_pools()
        assert len(pools) == 2

    def test_list_pools_filtered_by_tenant(self, mgr):
        mgr.create_pool(tenant_id="orga-a")
        mgr.create_pool(tenant_id="orga-b")
        pools = mgr.list_pools(tenant_id="orga-a")
        assert len(pools) == 1
        assert pools[0].tenant_id == "orga-a"

    def test_record_processing(self, mgr):
        pool = mgr.create_pool(tenant_id="orga-meter")
        mgr.record_processing(pool.pool_id, messages=1000, errors=5)
        updated = mgr.get_pool(pool.pool_id)
        assert updated.total_messages_processed == 1000
        assert updated.total_errors == 5

    def test_status(self, mgr):
        mgr.create_pool(tenant_id="orga-a", worker_count=3)
        mgr.create_pool(tenant_id="orga-b", worker_count=2)
        status = mgr.status()
        assert status["total_pools"] == 2
        assert status["running_pools"] == 2
        assert status["total_active_workers"] == 5

    def test_es_index_prefix_is_tenant_specific(self, mgr):
        pool_a = mgr.create_pool(tenant_id="orga-acme")
        pool_b = mgr.create_pool(tenant_id="orgb-globex")
        assert pool_a.es_index_prefix != pool_b.es_index_prefix
        assert "acme" in pool_a.es_index_prefix.lower() or "orga" in pool_a.es_index_prefix.lower()
