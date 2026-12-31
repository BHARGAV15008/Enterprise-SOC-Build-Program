"""governance.msp — Managed Service Provider (MSP) edition.

Per-tenant data-plane isolation for multi-tenant deployments where
visualization-level multi-tenancy (Kibana Spaces) is insufficient.

This module provides:
  1. Per-tenant Wazuh worker pool management
  2. Per-tenant credential scoping (credentials are tenant-scoped in the vault)
  3. Usage metering (device count + EPS + storage per tenant)
  4. Billing-grade usage records
"""
from .tenant_pool import TenantPoolManager, TenantPool, PoolStatus
from .metering import UsageMeter, UsageRecord, BillingReport

__all__ = [
    "TenantPoolManager", "TenantPool", "PoolStatus",
    "UsageMeter", "UsageRecord", "BillingReport",
]
