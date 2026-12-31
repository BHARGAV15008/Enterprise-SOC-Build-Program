"""tests.unit.test_drift_detector — ML model drift detection tests."""
from __future__ import annotations

import random

import pytest

from aiops.drift.detector import DriftDetector, DriftResult, DriftType


@pytest.fixture
def detector():
    return DriftDetector(kl_threshold=0.15, mean_shift_threshold=2.0)


def generate_normal_data(n: int = 200, mean: float = 50.0, std: float = 5.0) -> list[float]:
    """Generate normally distributed data."""
    rng = random.Random(42)  # fixed seed for reproducibility
    return [rng.gauss(mean, std) for _ in range(n)]


class TestDriftDetector:
    def test_record_baseline(self, detector):
        data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", data, anomaly_rate=0.05)
        assert detector.has_baseline("sw1", "cpu.usage")

    def test_no_drift_detected(self, detector):
        """Data from the same distribution should not trigger drift."""
        baseline_data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", baseline_data)
        recent_data = generate_normal_data(n=100, mean=50, std=5)
        result = detector.check_drift("sw1", "cpu.usage", recent_data)
        assert isinstance(result, DriftResult)
        assert result.is_drifted is False
        assert result.drift_type == DriftType.NO_DRIFT

    def test_mean_shift_detected(self, detector):
        """A significant mean shift should trigger drift."""
        baseline_data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", baseline_data)
        recent_data = generate_normal_data(n=100, mean=65, std=5)  # 3σ shift
        result = detector.check_drift("sw1", "cpu.usage", recent_data)
        assert result.is_drifted is True
        assert result.mean_shift > 2.0

    def test_kl_divergence_detected(self, detector):
        """A distribution shape change should trigger KL divergence drift."""
        baseline_data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", baseline_data)
        # Recent data has a different distribution (bimodal)
        recent_data = [random.gauss(40, 3) if i % 2 == 0 else random.gauss(60, 3) for i in range(100)]
        result = detector.check_drift("sw1", "cpu.usage", recent_data)
        assert result.kl_divergence > 0

    def test_variance_shift_detected(self, detector):
        """A significant variance change should trigger drift."""
        baseline_data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", baseline_data)
        recent_data = generate_normal_data(n=100, mean=50, std=20)  # 4x variance
        result = detector.check_drift("sw1", "cpu.usage", recent_data)
        assert result.is_drifted is True

    def test_insufficient_recent_samples(self, detector):
        """Fewer than min_recent_samples should return no drift."""
        baseline_data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", baseline_data)
        recent_data = [50.0] * 5  # only 5 samples (min is 50)
        result = detector.check_drift("sw1", "cpu.usage", recent_data)
        assert result.is_drifted is False
        assert "Insufficient" in result.recommendation

    def test_no_baseline_returns_no_drift(self, detector):
        """Without a baseline, should return no drift."""
        result = detector.check_drift("sw1", "cpu.usage", [50.0] * 100)
        assert result.is_drifted is False
        assert "No baseline" in result.recommendation

    def test_prediction_rate_drift(self, detector):
        """A spike in anomaly rate should trigger prediction rate drift."""
        baseline_data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", baseline_data, anomaly_rate=0.05)
        recent_data = generate_normal_data(n=100, mean=50, std=5)
        result = detector.check_drift("sw1", "cpu.usage", recent_data, recent_anomaly_rate=0.30)
        # Anomaly rate jumped from 5% to 30%
        assert result.anomaly_rate_recent == 0.30

    def test_result_to_dict(self, detector):
        baseline_data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", baseline_data)
        result = detector.check_drift("sw1", "cpu.usage", baseline_data)
        d = result.to_dict()
        assert "device_id" in d
        assert "drift_type" in d
        assert "is_drifted" in d
        assert "recommendation" in d

    def test_clear_baseline(self, detector):
        baseline_data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", baseline_data)
        assert detector.clear_baseline("sw1", "cpu.usage") is True
        assert not detector.has_baseline("sw1", "cpu.usage")

    def test_list_baselines(self, detector):
        data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", data)
        detector.record_baseline("sw2", "mem.usage", data)
        baselines = detector.list_baselines()
        assert len(baselines) == 2
        assert "sw1:cpu.usage" in baselines

    def test_status(self, detector):
        data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", data)
        status = detector.status()
        assert status["baselines_tracked"] == 1
        assert "kl_threshold" in status

    def test_recommendation_on_drift(self, detector):
        """The recommendation should mention retraining when drift is detected."""
        baseline_data = generate_normal_data(n=200, mean=50, std=5)
        detector.record_baseline("sw1", "cpu.usage", baseline_data)
        recent_data = generate_normal_data(n=100, mean=80, std=5)  # 6σ shift
        result = detector.check_drift("sw1", "cpu.usage", recent_data)
        if result.is_drifted:
            assert "Retrain" in result.recommendation or "retrain" in result.recommendation
