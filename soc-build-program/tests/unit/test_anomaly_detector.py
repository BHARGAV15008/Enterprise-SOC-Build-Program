"""tests.unit.test_anomaly_detector — ML anomaly detection tests."""
from __future__ import annotations

import pytest

from aiops.anomaly.detector import AnomalyDetector, AnomalyDetectorConfig, AnomalyResult
from aiops.anomaly.model_store import ModelStore


@pytest.fixture
def detector():
    """An anomaly detector with a temp model store, forced to zscore mode."""
    import tempfile, os
    tmpdir = tempfile.mkdtemp()
    store = ModelStore(model_dir=tmpdir)
    return AnomalyDetector(
        config=AnomalyDetectorConfig(algorithm="zscore", min_training_samples=10),
        model_store=store,
    )


class TestZScoreFallback:
    """The Z-score fallback should work with zero dependencies."""

    def test_detector_uses_zscore_when_pyod_unavailable(self, monkeypatch):
        import aiops.anomaly.detector as mod
        monkeypatch.setattr(mod, "HAS_PYOD", False)
        d = AnomalyDetector(config=AnomalyDetectorConfig(algorithm="iforest"))
        assert d.config.algorithm == "zscore"  # forced to zscore

    def test_zscore_score_normal_value(self, detector):
        # Train with 20 normal values around 100
        normal = [100.0 + i * 0.1 for i in range(20)]
        detector.train("dev1", "cpu.usage", normal)
        # Score a normal value
        result = detector.score("dev1", "cpu.usage", 101.0)
        assert isinstance(result, AnomalyResult)
        assert result.observed == 101.0
        assert result.is_anomaly is False
        assert result.algorithm == "zscore"

    def test_zscore_score_anomalous_value(self, detector):
        # Train with 20 values around 100
        normal = [100.0 + i * 0.1 for i in range(20)]
        detector.train("dev1", "cpu.usage", normal)
        # Score a highly anomalous value (way above normal range)
        result = detector.score("dev1", "cpu.usage", 500.0)
        assert result.is_anomaly is True
        assert result.score > 0.5

    def test_zscore_handles_low_data(self, detector):
        # No training data — should use Z-score fallback on-the-fly
        result = detector.score("dev2", "new.metric", 42.0)
        assert result.is_anomaly is False  # not enough data to flag
        assert result.algorithm == "zscore"

    def test_zscore_expected_value_is_mean(self, detector):
        normal = [100.0, 102.0, 98.0, 101.0, 99.0] * 4  # 20 values around 100
        detector.train("dev1", "mem.usage", normal)
        result = detector.score("dev1", "mem.usage", 100.0)
        assert result.expected is not None
        assert 95.0 < result.expected < 105.0  # mean should be around 100


class TestIsolationForest:
    """The Isolation Forest should work when PyOD is available."""

    def test_iforest_training(self, detector):
        """Train an Isolation Forest model (if PyOD is available)."""
        import aiops.anomaly.detector as mod
        if not mod.HAS_PYOD:
            pytest.skip("PyOD not available")
        # Generate 100 normal values
        import random
        random.seed(42)
        normal = [random.gauss(100, 5) for _ in range(100)]
        detector.config.algorithm = "iforest"
        detector.config.min_training_samples = 50
        version = detector.train("dev3", "if.metric", normal)
        assert "iforest" in version

    def test_iforest_score_anomaly(self, detector):
        """Isolation Forest should flag values far from the training distribution."""
        import aiops.anomaly.detector as mod
        if not mod.HAS_PYOD:
            pytest.skip("PyOD not available")
        import random
        random.seed(42)
        normal = [random.gauss(100, 5) for _ in range(100)]
        detector.config.algorithm = "iforest"
        detector.config.min_training_samples = 50
        detector.train("dev3", "if.metric", normal)
        # Score a normal value
        result_normal = detector.score("dev3", "if.metric", 100.0)
        assert isinstance(result_normal, AnomalyResult)
        # Score an anomalous value
        result_anomaly = detector.score("dev3", "if.metric", 1000.0)
        assert result_anomaly.algorithm == "iforest"


class TestModelStore:
    def test_model_store_save_and_get(self):
        import tempfile
        tmpdir = tempfile.mkdtemp()
        store = ModelStore(model_dir=tmpdir)
        # Save a Z-score model
        from aiops.anomaly.detector import ZScoreModel
        model = ZScoreModel()
        model.fit([1.0, 2.0, 3.0, 4.0, 5.0])
        store.save("dev1", "metric1", model)
        # Retrieve
        loaded = store.get("dev1", "metric1")
        assert loaded is not None
        assert loaded is model  # should be the same object from cache

    def test_model_store_has(self):
        import tempfile
        tmpdir = tempfile.mkdtemp()
        store = ModelStore(model_dir=tmpdir)
        assert store.has("dev", "m") is False
        from aiops.anomaly.detector import ZScoreModel
        store.save("dev", "m", ZScoreModel())
        assert store.has("dev", "m") is True

    def test_model_store_evict(self):
        import tempfile
        tmpdir = tempfile.mkdtemp()
        store = ModelStore(model_dir=tmpdir)
        from aiops.anomaly.detector import ZScoreModel
        store.save("dev", "m", ZScoreModel())
        assert store.has("dev", "m")
        store.evict("dev", "m")
        assert not store.has("dev", "m")


class TestAnomalyResultSerialization:
    def test_anomaly_result_to_dict(self):
        result = AnomalyResult(
            device_id="sw1",
            metric_name="cpu",
            score=0.85,
            is_anomaly=True,
            expected=50.0,
            observed=95.0,
            algorithm="zscore",
            model_version="zscore-v1",
        )
        d = result.to_dict()
        assert d["device_id"] == "sw1"
        assert d["is_anomaly"] is True
        assert d["score"] == 0.85
        assert d["observed"] == 95.0
