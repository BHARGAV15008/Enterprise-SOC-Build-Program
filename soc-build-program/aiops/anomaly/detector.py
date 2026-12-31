"""aiops.anomaly.detector — ML-based anomaly detection.

Primary: Isolation Forest (PyOD library) — 100 trees, contamination=0.05
Fallback: Z-score (rolling window=100, threshold=3σ) — zero dependencies

Each (device_id, metric_name) pair gets its own model. Models are trained
on 30 days of historical data, retrained weekly, and scored in real-time
(< 1ms per metric per model).
"""
from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from .model_store import ModelStore

# Check if PyOD is available (falls back to Z-score if not)
try:
    from pyod.models.iforest import IForest
    HAS_PYOD = True
except ImportError:
    HAS_PYOD = False


@dataclass
class AnomalyDetectorConfig:
    """Configuration for the anomaly detector.

    Default contamination=0.05 means we expect 5% of data to be anomalous.
    """
    algorithm: str = "iforest"       # "iforest" | "zscore"
    contamination: float = 0.05
    n_estimators: int = 100          # for Isolation Forest
    max_samples: int = 256
    min_training_samples: int = 50   # need at least 50 data points to train
    zscore_threshold: float = 3.0     # 3σ for Z-score fallback
    zscore_window: int = 100          # rolling window size
    anomaly_threshold: float = 0.7   # score > 0.7 = anomaly


@dataclass
class AnomalyResult:
    """Result of scoring a single metric value."""
    device_id: str
    metric_name: str
    score: float                    # 0.0 (normal) to 1.0 (anomalous)
    is_anomaly: bool
    expected: float | None           # expected value (mean or model prediction)
    observed: float                  # actual value
    algorithm: str                   # "iforest" or "zscore"
    model_version: str
    scored_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "device_id": self.device_id,
            "metric_name": self.metric_name,
            "score": round(self.score, 4),
            "is_anomaly": self.is_anomaly,
            "expected": self.expected,
            "observed": self.observed,
            "algorithm": self.algorithm,
            "model_version": self.model_version,
            "scored_at": self.scored_at,
        }


class ZScoreModel:
    """Simple rolling Z-score model (fallback when PyOD unavailable).

    Maintains a rolling window of the last N values. Computes the Z-score
    of the new value. If |z| > threshold, it's an anomaly.
    """
    def __init__(self, window: int = 100, threshold: float = 3.0):
        self.window = window
        self.threshold = threshold
        self._values: deque[float] = deque(maxlen=window)
        self.version = "zscore-v1"

    def fit(self, data: list[float]) -> None:
        """Pre-populate the rolling window with historical data."""
        self._values.extend(data[-self.window:])

    def score(self, value: float) -> tuple[float, bool, float]:
        """Score a new value. Returns (score, is_anomaly, expected_mean).

        Score is |z| / (threshold * 2), clamped to [0, 1].
        """
        if len(self._values) < 10:
            # Not enough data — accept everything
            self._values.append(value)
            return 0.0, False, value
        mean = float(np.mean(self._values))
        std = float(np.std(self._values))
        if std < 1e-10:
            # No variance — everything is "normal"
            self._values.append(value)
            return 0.0, False, mean
        z = abs(value - mean) / std
        score = min(z / (self.threshold * 2), 1.0)
        is_anomaly = z > self.threshold
        self._values.append(value)
        return score, is_anomaly, mean


class AnomalyDetector:
    """Per-metric anomaly detector.

    Maintains a ModelStore with one model per (device_id, metric_name).
    If a model doesn't exist, trains one on the first batch of data.

    Usage:
        detector = AnomalyDetector()
        # Train on historical data
        detector.train("sw1", "interface.eth0.in.bytes", historical_values)
        # Score new value
        result = detector.score("sw1", "interface.eth0.in.bytes", 12345.0)
        if result.is_anomaly:
            alert_soc(result)
    """
    def __init__(self, config: AnomalyDetectorConfig | None = None,
                 model_store: ModelStore | None = None):
        self.config = config or AnomalyDetectorConfig()
        self.model_store = model_store or ModelStore()
        # Force Z-score if PyOD unavailable
        if not HAS_PYOD and self.config.algorithm == "iforest":
            self.config.algorithm = "zscore"

    def train(self, device_id: str, metric_name: str, values: list[float]) -> str:
        """Train (or retrain) a model for a metric. Returns the model version.

        values: list of historical metric values (at least min_training_samples).
        """
        if len(values) < self.config.min_training_samples:
            # Not enough data — use Z-score (works with less data)
            self.config.algorithm = "zscore"

        if self.config.algorithm == "iforest":
            model = IForest(
                n_estimators=self.config.n_estimators,
                max_samples=self.config.max_samples,
                contamination=self.config.contamination,
                random_state=42,
            )
            arr = np.array(values).reshape(-1, 1)
            model.fit(arr)
            version = f"iforest-v1-{int(time.time())}"
        else:
            model = ZScoreModel(
                window=self.config.zscore_window,
                threshold=self.config.zscore_threshold,
            )
            model.fit(values)
            version = model.version

        self.model_store.save(device_id, metric_name, model)
        return version

    def score(self, device_id: str, metric_name: str, value: float) -> AnomalyResult:
        """Score a single metric value. Returns AnomalyResult.

        If no model exists, trains one on-the-fly with a Z-score fallback
        (which requires no historical data).
        """
        model = self.model_store.get(device_id, metric_name)
        if model is None:
            # No model — use Z-score (trains on the fly with this single value)
            model = ZScoreModel(
                window=self.config.zscore_window,
                threshold=self.config.zscore_threshold,
            )
            self.model_store.save(device_id, metric_name, model)

        if isinstance(model, ZScoreModel):
            score, is_anomaly, expected = model.score(value)
            return AnomalyResult(
                device_id=device_id,
                metric_name=metric_name,
                score=score,
                is_anomaly=is_anomaly,
                expected=expected,
                observed=value,
                algorithm="zscore",
                model_version=model.version,
            )
        else:
            # Isolation Forest
            arr = np.array([[value]])
            raw_score = model.decision_function(arr)[0]  # lower = more anomalous
            # Convert to 0-1 scale (0 = normal, 1 = anomalous)
            # IForest decision_function returns negative for anomalies
            # We invert + normalize
            score = max(0.0, min(1.0, -raw_score / 2.0))  # rough normalization
            is_anomaly = bool(model.predict(arr)[0] == 1)
            # For IForest, "expected" is the training mean
            expected = float(np.mean(model.tree_.threshold)) if hasattr(model, 'tree_') else None
            return AnomalyResult(
                device_id=device_id,
                metric_name=metric_name,
                score=score,
                is_anomaly=is_anomaly or score > self.config.anomaly_threshold,
                expected=expected,
                observed=value,
                algorithm="iforest",
                model_version=f"iforest-v1",
            )

    def score_batch(self, device_id: str, metric_name: str,
                    values: list[float]) -> list[AnomalyResult]:
        """Score multiple values for a metric (batch mode)."""
        return [self.score(device_id, metric_name, v) for v in values]

    def status(self) -> dict:
        return {
            "algorithm": self.config.algorithm,
            "pyod_available": HAS_PYOD,
            "models_cached": len(self.model_store.list_models()),
            "model_keys": self.model_store.list_models()[:10],  # first 10 for brevity
            "config": {
                "contamination": self.config.contamination,
                "n_estimators": self.config.n_estimators,
                "anomaly_threshold": self.config.anomaly_threshold,
                "min_training_samples": self.config.min_training_samples,
            },
        }
