"""aiops.suppression — Topology-aware alert storm suppression.

When a core device (high betweenness centrality) fails, suppress all alerts
from devices in its blast radius. Emit a single "root cause" alert for the
failed device. Auto-unsuppress when the device recovers (or after 30 min timeout).
"""
from .storm_suppressor import AlertStormSuppressor, SuppressionRule, SuppressedAlert

__all__ = ["AlertStormSuppressor", "SuppressionRule", "SuppressedAlert"]
