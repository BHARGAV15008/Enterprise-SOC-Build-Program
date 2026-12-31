"""aiops.drift — ML model drift detection for anomaly models.

Monitors anomaly detection models for concept drift — when the statistical
properties of the input data change over time, making the trained model
less accurate.

Detection methods:
  1. KL divergence between recent data distribution and training distribution
  2. Prediction rate drift (if anomaly rate spikes or drops unexpectedly)
  3. Feature mean shift detection

When drift is detected, triggers automatic model retraining.
"""
from .detector import DriftDetector, DriftResult, DriftType

__all__ = ["DriftDetector", "DriftResult", "DriftType"]
