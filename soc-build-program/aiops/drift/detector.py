"""aiops.drift.detector — ML model drift detection via KL divergence.

Detects when an anomaly detection model needs retraining by comparing
the distribution of recent data against the distribution at training time.

If KL divergence > threshold, the model has drifted and should be retrained.

Usage:
    detector = DriftDetector(kl_threshold=0.15)
    # Record training-time distribution
    detector.record_baseline("sw1", "cpu.usage", training_values)
    # Check for drift on new data
    result = detector.check_drift("sw1", "cpu.usage", recent_values)
    if result.is_drifted:
        retrain_model("sw1", "cpu.usage")
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import numpy as np


class DriftType(str, Enum):
    NO_DRIFT = "no_drift"
    KL_DIVERGENCE = "kl_divergence"          # distribution shifted
    PREDICTION_RATE = "prediction_rate"       # anomaly rate changed
    MEAN_SHIFT = "mean_shift"                  # feature mean moved
    VARIANCE_SHIFT = "variance_shift"          # feature variance changed


@dataclass
class DriftResult:
    """Result of a drift check."""
    device_id: str
    metric_name: str
    drift_type: DriftType = DriftType.NO_DRIFT
    is_drifted: bool = False
    kl_divergence: float = 0.0
    mean_shift: float = 0.0           # absolute difference in mean
    variance_ratio: float = 1.0        # recent_var / baseline_var
    anomaly_rate_baseline: float = 0.0
    anomaly_rate_recent: float = 0.0
    confidence: float = 0.0
    recommendation: str = ""
    checked_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "device_id": self.device_id,
            "metric_name": self.metric_name,
            "drift_type": self.drift_type.value,
            "is_drifted": self.is_drifted,
            "kl_divergence": round(self.kl_divergence, 4),
            "mean_shift": round(self.mean_shift, 4),
            "variance_ratio": round(self.variance_ratio, 4),
            "anomaly_rate_baseline": round(self.anomaly_rate_baseline, 4),
            "anomaly_rate_recent": round(self.anomaly_rate_recent, 4),
            "confidence": round(self.confidence, 4),
            "recommendation": self.recommendation,
            "checked_at": self.checked_at,
        }


class DriftDetector:
    """Detects ML model drift via KL divergence + mean/variance shift.

    Usage:
        detector = DriftDetector(kl_threshold=0.15, mean_shift_threshold=2.0)
        # Record the baseline (training-time) distribution
        detector.record_baseline("sw1", "cpu.usage", [training_values])
        # Later, check for drift on new data
        result = detector.check_drift("sw1", "cpu.usage", [recent_values])
        if result.is_drifted:
            print(f"Drift detected: {result.drift_type} — {result.recommendation}")
    """

    def __init__(
        self,
        kl_threshold: float = 0.15,        # KL divergence threshold
        mean_shift_threshold: float = 2.0,  # std deviations
        variance_ratio_threshold: float = 2.0,  # recent_var / baseline_var
        anomaly_rate_delta: float = 0.15,    # absolute change in anomaly rate
        min_recent_samples: int = 50,
        n_bins: int = 20,                    # histogram bins for KL divergence
    ):
        self.kl_threshold = kl_threshold
        self.mean_shift_threshold = mean_shift_threshold
        self.variance_ratio_threshold = variance_ratio_threshold
        self.anomaly_rate_delta = anomaly_rate_delta
        self.min_recent_samples = min_recent_samples
        self.n_bins = n_bins
        # Baseline statistics per (device_id, metric_name)
        self._baselines: dict[str, dict[str, float]] = {}

    def _key(self, device_id: str, metric_name: str) -> str:
        return f"{device_id}:{metric_name}"

    def record_baseline(
        self,
        device_id: str,
        metric_name: str,
        training_values: list[float],
        anomaly_rate: float = 0.05,
    ) -> None:
        """Record the baseline distribution from training data.

        Stores: mean, std, histogram (for KL divergence), anomaly rate.
        """
        if len(training_values) < 10:
            return
        arr = np.array(training_values)
        key = self._key(device_id, metric_name)

        # Build histogram for KL divergence
        hist, bin_edges = np.histogram(arr, bins=self.n_bins, density=True)
        # Normalize histogram to get probability distribution
        hist_sum = hist.sum()
        if hist_sum > 0:
            hist = hist / hist_sum
        else:
            hist = np.ones(self.n_bins) / self.n_bins  # uniform

        self._baselines[key] = {
            "mean": float(np.mean(arr)),
            "std": float(np.std(arr)),
            "hist": hist.tolist(),
            "bin_edges": bin_edges.tolist(),
            "min": float(np.min(arr)),
            "max": float(np.max(arr)),
            "anomaly_rate": anomaly_rate,
            "sample_count": len(training_values),
            "recorded_at": time.time(),
        }

    def check_drift(
        self,
        device_id: str,
        metric_name: str,
        recent_values: list[float],
        recent_anomaly_rate: float | None = None,
    ) -> DriftResult:
        """Check if the recent data has drifted from the baseline.

        Returns a DriftResult with the drift type + recommendation.
        """
        key = self._key(device_id, metric_name)
        baseline = self._baselines.get(key)

        if baseline is None:
            return DriftResult(
                device_id=device_id,
                metric_name=metric_name,
                recommendation="No baseline recorded — train a model first.",
            )

        if len(recent_values) < self.min_recent_samples:
            return DriftResult(
                device_id=device_id,
                metric_name=metric_name,
                recommendation=f"Insufficient recent samples ({len(recent_values)} < {self.min_recent_samples}). Collect more data.",
            )

        arr = np.array(recent_values)
        result = DriftResult(
            device_id=device_id,
            metric_name=metric_name,
            anomaly_rate_baseline=baseline["anomaly_rate"],
            anomaly_rate_recent=recent_anomaly_rate or 0.0,
        )

        # ─── 1. KL divergence ─────────────────────────────────────────────
        kl = self._kl_divergence(baseline, arr)
        result.kl_divergence = kl

        # ─── 2. Mean shift ────────────────────────────────────────────────
        recent_mean = float(np.mean(arr))
        baseline_mean = baseline["mean"]
        baseline_std = baseline["std"]
        if baseline_std > 0:
            mean_shift_std = abs(recent_mean - baseline_mean) / baseline_std
        else:
            mean_shift_std = 0.0
        result.mean_shift = mean_shift_std

        # ─── 3. Variance ratio ────────────────────────────────────────────
        recent_var = float(np.var(arr))
        baseline_var = baseline_std ** 2
        if baseline_var > 0:
            var_ratio = recent_var / baseline_var
        else:
            var_ratio = 1.0
        result.variance_ratio = var_ratio

        # ─── 4. Anomaly rate drift ────────────────────────────────────────
        if recent_anomaly_rate is not None:
            rate_delta = abs(recent_anomaly_rate - baseline["anomaly_rate"])
        else:
            rate_delta = 0.0

        # ─── 5. Determine drift type ─────────────────────────────────────
        if kl > self.kl_threshold:
            result.drift_type = DriftType.KL_DIVERGENCE
            result.is_drifted = True
            result.recommendation = (
                f"KL divergence ({kl:.3f}) exceeds threshold ({self.kl_threshold}). "
                f"The data distribution has shifted. Retrain the model."
            )
        elif mean_shift_std > self.mean_shift_threshold:
            result.drift_type = DriftType.MEAN_SHIFT
            result.is_drifted = True
            result.recommendation = (
                f"Mean shifted {mean_shift_std:.1f}σ from baseline. "
                f"Recent mean={recent_mean:.2f}, baseline={baseline_mean:.2f}. Retrain."
            )
        elif var_ratio > self.variance_ratio_threshold or var_ratio < 1.0 / self.variance_ratio_threshold:
            result.drift_type = DriftType.VARIANCE_SHIFT
            result.is_drifted = True
            result.recommendation = (
                f"Variance ratio={var_ratio:.2f} (threshold={self.variance_ratio_threshold}). "
                f"Data volatility changed. Retrain."
            )
        elif rate_delta > self.anomaly_rate_delta:
            result.drift_type = DriftType.PREDICTION_RATE
            result.is_drifted = True
            result.recommendation = (
                f"Anomaly rate changed from {baseline['anomaly_rate']:.2%} to {recent_anomaly_rate:.2%}. "
                f"Model may be over/under-fitting. Retrain."
            )
        else:
            result.drift_type = DriftType.NO_DRIFT
            result.is_drifted = False
            result.recommendation = "No drift detected. Model is performing within expected parameters."

        # Confidence: higher KL + mean shift = higher confidence in drift detection
        result.confidence = min(1.0, kl / (self.kl_threshold * 3) + mean_shift_std / (self.mean_shift_threshold * 3))

        return result

    def _kl_divergence(self, baseline: dict, recent: np.ndarray) -> float:
        """Compute KL divergence between baseline and recent distributions."""
        baseline_hist = np.array(baseline["hist"])
        bin_edges = np.array(baseline["bin_edges"])

        # Build recent histogram using the SAME bin edges as baseline
        recent_hist, _ = np.histogram(recent, bins=bin_edges, density=True)
        recent_sum = recent_hist.sum()
        if recent_sum > 0:
            recent_hist = recent_hist / recent_sum
        else:
            recent_hist = np.ones(self.n_bins) / self.n_bins

        # KL(P || Q) = sum(P_i * log(P_i / Q_i))
        # P = recent, Q = baseline
        # Add small epsilon to avoid log(0)
        eps = 1e-10
        kl = np.sum(recent_hist * np.log((recent_hist + eps) / (baseline_hist + eps)))
        return float(max(0.0, kl))  # KL is always >= 0

    def list_baselines(self) -> list[str]:
        """List all (device, metric) pairs with recorded baselines."""
        return list(self._baselines.keys())

    def has_baseline(self, device_id: str, metric_name: str) -> bool:
        return self._key(device_id, metric_name) in self._baselines

    def clear_baseline(self, device_id: str, metric_name: str) -> bool:
        key = self._key(device_id, metric_name)
        if key in self._baselines:
            del self._baselines[key]
            return True
        return False

    def status(self) -> dict:
        return {
            "kl_threshold": self.kl_threshold,
            "mean_shift_threshold": self.mean_shift_threshold,
            "variance_ratio_threshold": self.variance_ratio_threshold,
            "baselines_tracked": len(self._baselines),
            "min_recent_samples": self.min_recent_samples,
            "n_bins": self.n_bins,
        }
