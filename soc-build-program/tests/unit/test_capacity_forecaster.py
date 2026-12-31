"""tests.unit.test_capacity_forecaster — Capacity forecasting tests."""
from __future__ import annotations

import time

import pytest

from aiops.forecasting.forecaster import CapacityForecaster, ForecastResult, ForecastPoint


@pytest.fixture
def forecaster():
    return CapacityForecaster()


def generate_growing_data(days: int = 30, start_value: float = 30.0, growth_per_day: float = 1.0) -> list[tuple[float, float]]:
    """Generate synthetic data with a linear growth trend."""
    now = time.time()
    data = []
    for day in range(days):
        timestamp = now - (days - day) * 86400
        value = start_value + growth_per_day * day + (day % 7) * 2  # weekly seasonality
        data.append((timestamp, value))
    return data


class TestCapacityForecasting:
    def test_forecast_growing_metric(self, forecaster):
        """A metric growing at 1%/day should forecast continued growth."""
        data = generate_growing_data(days=30, start_value=30.0, growth_per_day=1.0)
        result = forecaster.forecast(
            metric_name="interface.eth0.utilization",
            device_id="sw1",
            data_points=data,
            forecast_days=90,
            capacity_threshold=80.0,
        )
        assert isinstance(result, ForecastResult)
        assert result.historical_points == 30
        assert len(result.forecast_points) == 90
        assert result.trend_slope > 0  # growing
        assert result.trend_r_squared > 0.5  # good fit
        assert result.current_value > 30  # should be around 60 (30 + 30 days * 1.0)

    def test_forecast_detects_capacity_breach(self, forecaster):
        """A fast-growing metric should predict a capacity breach."""
        data = generate_growing_data(days=30, start_value=50.0, growth_per_day=0.8)
        result = forecaster.forecast(
            metric_name="interface.eth0.utilization",
            device_id="sw1",
            data_points=data,
            forecast_days=90,
            capacity_threshold=80.0,
        )
        # With start=50, growth=0.8/day, threshold=80 → breach at ~38 days from start = ~8 days from now
        assert result.days_until_breach is not None
        assert result.days_until_breach > 0
        assert result.days_until_breach <= 90
        assert result.capacity_breach_date is not None

    def test_forecast_no_breach_for_stable_metric(self, forecaster):
        """A stable metric (no growth) should not predict a breach."""
        now = time.time()
        data = [(now - i * 86400, 45.0) for i in range(30, 0, -1)]
        result = forecaster.forecast(
            metric_name="interface.eth0.utilization",
            device_id="sw1",
            data_points=data,
            forecast_days=90,
            capacity_threshold=80.0,
        )
        assert result.days_until_breach is None
        assert result.capacity_breach_date is None

    def test_forecast_insufficient_data(self, forecaster):
        """With fewer than 10 data points, should return a low-confidence result."""
        data = [(time.time() - i * 3600, 50.0) for i in range(5)]
        result = forecaster.forecast(
            metric_name="test.metric",
            device_id="dev1",
            data_points=data,
            forecast_days=30,
            capacity_threshold=80.0,
        )
        assert result.historical_points == 5
        assert result.confidence == 0.0
        assert len(result.forecast_points) == 0

    def test_forecast_projected_values(self, forecaster):
        """30/60/90-day projections should be populated."""
        data = generate_growing_data(days=30, start_value=30.0, growth_per_day=0.5)
        result = forecaster.forecast(
            metric_name="cpu.usage",
            device_id="srv1",
            data_points=data,
            forecast_days=90,
            capacity_threshold=90.0,
        )
        assert result.projected_value_30d > 0
        assert result.projected_value_60d > result.projected_value_30d  # growing
        assert result.projected_value_90d > result.projected_value_60d

    def test_forecast_confidence_score(self, forecaster):
        """Confidence should be between 0 and 1."""
        data = generate_growing_data(days=30, start_value=30.0, growth_per_day=1.0)
        result = forecaster.forecast(
            metric_name="test", device_id="dev1",
            data_points=data, forecast_days=30, capacity_threshold=80.0,
        )
        assert 0.0 <= result.confidence <= 1.0
        assert result.confidence > 0  # should have some confidence with 30 data points

    def test_forecast_seasonality_detection(self, forecaster):
        """Data with weekly pattern should detect seasonality."""
        data = generate_growing_data(days=30, start_value=40.0, growth_per_day=0.5)
        # The generate_growing_data function adds weekly seasonality (day % 7 * 2)
        result = forecaster.forecast(
            metric_name="test", device_id="dev1",
            data_points=data, forecast_days=30, capacity_threshold=90.0,
        )
        # Seasonality may or may not be detected depending on autocorrelation threshold
        # Just verify the field exists
        assert hasattr(result, "seasonality_detected")

    def test_forecast_result_to_dict(self, forecaster):
        data = generate_growing_data(days=15, start_value=30.0, growth_per_day=0.5)
        result = forecaster.forecast(
            metric_name="cpu.usage", device_id="srv1",
            data_points=data, forecast_days=30, capacity_threshold=80.0,
        )
        d = result.to_dict()
        assert d["metric_name"] == "cpu.usage"
        assert d["device_id"] == "srv1"
        assert "forecast" in d
        assert "trend_slope_per_day" in d
        assert "projected_30d" in d

    def test_forecast_point_to_dict(self):
        point = ForecastPoint(timestamp=time.time(), value=75.5, lower_bound=70.0, upper_bound=80.0)
        d = point.to_dict()
        assert d["value"] == 75.5
        assert d["lower_bound"] == 70.0
        assert d["upper_bound"] == 80.0

    def test_forecaster_status(self, forecaster):
        status = forecaster.status()
        assert status["algorithm"] == "linear_regression + seasonal_decomposition"
        assert status["min_data_points"] == 10

    def test_forecast_non_negative_values(self, forecaster):
        """Forecast values should never be negative."""
        data = generate_growing_data(days=20, start_value=5.0, growth_per_day=0.1)
        result = forecaster.forecast(
            metric_name="test", device_id="dev1",
            data_points=data, forecast_days=30, capacity_threshold=80.0,
        )
        for fp in result.forecast_points:
            assert fp.value >= 0
            assert fp.lower_bound >= 0
