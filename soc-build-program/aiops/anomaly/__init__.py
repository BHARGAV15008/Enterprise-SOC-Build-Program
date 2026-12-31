"""aiops.anomaly — ML-based anomaly detection for network metrics.

Modules:
  - detector: AnomalyDetector (Isolation Forest + Z-score fallback)
  - model_store: Per-metric model persistence
  - scorer: Online scoring service
"""
from .detector import AnomalyDetector, AnomalyResult, AnomalyDetectorConfig
from .model_store import ModelStore

__all__ = [
    "AnomalyDetector", "AnomalyResult", "AnomalyDetectorConfig",
    "ModelStore",
]
