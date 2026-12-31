"""discovery.cmdb — Asset inventory reconciliation.

Compares discovered devices against the CMDB export (CSV or ServiceNow API)
to flag:
  - Rogue devices (discovered but not in CMDB)
  - Decommissioned devices (in CMDB but not discovered)
  - Stale entries (CMDB says device_type=X, discovery says device_type=Y)
"""
from .reconciler import CMDBReconciler, ReconciliationResult

__all__ = ["CMDBReconciler", "ReconciliationResult"]
