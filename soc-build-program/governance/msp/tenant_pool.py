"""governance.msp.tenant_pool — Per-tenant Wazuh worker pool management.

In MSP mode, each tenant gets its own dedicated Wazuh worker pool.
This ensures:
  - CPU/memory isolation (tenant A's polling load doesn't slow tenant B)
  - Network isolation (tenant A's workers can't see tenant B's devices)
  - Failure isolation (if tenant A's workers crash, tenant B is unaffected)

Architecture:
  Tenant A ──→ [worker-a1, worker-a2, worker-a3] ──→ ES index: wazuh-alerts-a-*
  Tenant B ──→ [worker-b1, worker-b2]               ──→ ES index: wazuh-alerts-b-*
  Tenant C ──→ [worker-c1]                           ──→ ES index: wazuh-alerts-c-*

Each tenant's workers are configured to:
  - Poll only devices belonging to that tenant
  - Use only credentials vaulted under that tenant_id
  - Write to tenant-specific ES indices (via index template prefix)
  - Be tagged with the tenant_id for monitoring + billing
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class PoolStatus(str, Enum):
    RUNNING = "running"
    STOPPED = "stopped"
    SCALING = "scaling"
    FAILED = "failed"


@dataclass
class TenantPool:
    """A dedicated worker pool for a single tenant."""
    pool_id: str
    tenant_id: str
    worker_count: int = 2
    min_workers: int = 1
    max_workers: int = 10
    status: PoolStatus = PoolStatus.STOPPED
    workers: list[str] = field(default_factory=list)  # worker IDs
    es_index_prefix: str = ""          # e.g., "wazuh-alerts-tenantA-"
    created_at: float = field(default_factory=time.time)
    last_scaled_at: float = 0.0
    total_messages_processed: int = 0
    total_errors: int = 0

    def to_dict(self) -> dict:
        return {
            "pool_id": self.pool_id,
            "tenant_id": self.tenant_id,
            "worker_count": self.worker_count,
            "min_workers": self.min_workers,
            "max_workers": self.max_workers,
            "status": self.status.value,
            "workers": self.workers,
            "es_index_prefix": self.es_index_prefix,
            "created_at": self.created_at,
            "last_scaled_at": self.last_scaled_at,
            "total_messages_processed": self.total_messages_processed,
            "total_errors": self.total_errors,
        }


class TenantPoolManager:
    """Manages per-tenant worker pools.

    Usage:
        mgr = TenantPoolManager()
        # Create a pool for a new tenant
        pool = mgr.create_pool(tenant_id="orga-acme", worker_count=3)
        # Scale up when load increases
        mgr.scale_pool(pool.pool_id, target_workers=5)
        # Get pool status for monitoring
        status = mgr.get_pool(pool.pool_id)
        # Stop a tenant's pool (e.g., for non-payment)
        mgr.stop_pool(pool.pool_id)
    """

    def __init__(self):
        self._pools: dict[str, TenantPool] = {}
        self._tenant_pools: dict[str, str] = {}  # tenant_id → pool_id

    def create_pool(
        self,
        tenant_id: str,
        worker_count: int = 2,
        min_workers: int = 1,
        max_workers: int = 10,
    ) -> TenantPool:
        """Create a dedicated worker pool for a tenant."""
        if tenant_id in self._tenant_pools:
            raise ValueError(f"Tenant {tenant_id} already has a pool: {self._tenant_pools[tenant_id]}")

        pool_id = f"pool-{uuid.uuid4().hex[:8]}"
        # Generate ES index prefix from tenant_id
        index_prefix = f"wazuh-alerts-{tenant_id.replace('-', '').lower()[:12]}-"

        pool = TenantPool(
            pool_id=pool_id,
            tenant_id=tenant_id,
            worker_count=worker_count,
            min_workers=min_workers,
            max_workers=max_workers,
            es_index_prefix=index_prefix,
            status=PoolStatus.RUNNING,
        )
        # Generate worker IDs
        pool.workers = [f"{pool_id}-worker-{i}" for i in range(worker_count)]

        self._pools[pool_id] = pool
        self._tenant_pools[tenant_id] = pool_id
        return pool

    def get_pool(self, pool_id: str) -> TenantPool | None:
        return self._pools.get(pool_id)

    def get_pool_for_tenant(self, tenant_id: str) -> TenantPool | None:
        pool_id = self._tenant_pools.get(tenant_id)
        if not pool_id:
            return None
        return self._pools.get(pool_id)

    def scale_pool(self, pool_id: str, target_workers: int) -> bool:
        """Scale a pool to a target worker count.

        Workers are added or removed to match the target. Respects min/max bounds.
        """
        pool = self._pools.get(pool_id)
        if pool is None:
            return False
        target = max(pool.min_workers, min(pool.max_workers, target_workers))
        if target == pool.worker_count:
            return True  # no change needed

        pool.status = PoolStatus.SCALING
        old_count = pool.worker_count

        if target > old_count:
            # Scale up: add workers
            for i in range(old_count, target):
                worker_id = f"{pool_id}-worker-{i}"
                pool.workers.append(worker_id)
        else:
            # Scale down: remove workers (remove from the end)
            pool.workers = pool.workers[:target]

        pool.worker_count = target
        pool.last_scaled_at = time.time()
        pool.status = PoolStatus.RUNNING
        return True

    def stop_pool(self, pool_id: str) -> bool:
        """Stop a tenant's pool (e.g., for non-payment or suspension)."""
        pool = self._pools.get(pool_id)
        if pool is None:
            return False
        pool.status = PoolStatus.STOPPED
        pool.workers = []
        return True

    def start_pool(self, pool_id: str) -> bool:
        """Restart a stopped pool."""
        pool = self._pools.get(pool_id)
        if pool is None:
            return False
        if pool.status != PoolStatus.STOPPED:
            return False
        pool.status = PoolStatus.RUNNING
        pool.workers = [f"{pool_id}-worker-{i}" for i in range(pool.worker_count)]
        return True

    def delete_pool(self, pool_id: str) -> bool:
        """Delete a pool entirely (tenant offboarded)."""
        pool = self._pools.get(pool_id)
        if pool is None:
            return False
        self._tenant_pools.pop(pool.tenant_id, None)
        del self._pools[pool_id]
        return True

    def list_pools(self, tenant_id: str | None = None) -> list[TenantPool]:
        """List all pools, optionally filtered by tenant."""
        pools = list(self._pools.values())
        if tenant_id:
            pools = [p for p in pools if p.tenant_id == tenant_id]
        return pools

    def record_processing(self, pool_id: str, messages: int, errors: int = 0) -> None:
        """Record that a pool processed messages (for billing/metering)."""
        pool = self._pools.get(pool_id)
        if pool is None:
            return
        pool.total_messages_processed += messages
        pool.total_errors += errors

    def status(self) -> dict:
        running = sum(1 for p in self._pools.values() if p.status == PoolStatus.RUNNING)
        stopped = sum(1 for p in self._pools.values() if p.status == PoolStatus.STOPPED)
        total_workers = sum(p.worker_count for p in self._pools.values() if p.status == PoolStatus.RUNNING)
        return {
            "total_pools": len(self._pools),
            "running_pools": running,
            "stopped_pools": stopped,
            "total_active_workers": total_workers,
        }
