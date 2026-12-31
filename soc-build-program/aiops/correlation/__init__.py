"""aiops.correlation — Alert correlation engine.

Modules:
  - fingerprint: Alert fingerprinting for dedup
  - engine: Temporal + topology-aware correlation engine
"""
from .engine import AlertCorrelationEngine, CorrelationGroup, AlertEvent
from .fingerprint import AlertFingerprinter, Fingerprint

__all__ = [
    "AlertCorrelationEngine", "CorrelationGroup", "AlertEvent",
    "AlertFingerprinter", "Fingerprint",
]
