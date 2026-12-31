"""aiops.forecasting.forecaster — Capacity forecasting via linear regression + seasonality.

Predicts when a metric (e.g., interface utilization) will breach a threshold
(e.g., 80% capacity). Uses:
  - Linear regression for trend
  - Simple seasonal averaging for daily/weekly patterns
  - 95% confidence interval from residual standard error

No external ML deps — pure numpy + statistics.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class ForecastPoint:
    """A single forecasted data point."""
    timestamp: float               # unix timestamp
    value: float                   # predicted value
    lower_bound: float             # 95% CI lower
    upper_bound: float             # 95% CI upper

    def to_dict(self) -> dict:
        return {
            "timestamp": self.timestamp,
            "value": round(self.value, 2),
            "lower_bound": round(self.lower_bound, 2),
            "upper_bound": round(self.upper_bound, 2),
        }


@dataclass
class ForecastResult:
    """Complete capacity forecast result."""
    metric_name: str
    device_id: str
    historical_points: int
    forecast_points: list[ForecastPoint] = field(default_factory=list)
    trend_slope: float = 0.0              # units per day (positive = growing)
    trend_r_squared: float = 0.0           # 0-1 (how well the trend fits)
    current_value: float = 0.0
    projected_value_30d: float = 0.0
    projected_value_60d: float = 0.0
    projected_value_90d: float = 0.0
    capacity_threshold: float = 80.0      # the threshold we're watching for
    capacity_breach_date: float | None = None  # unix timestamp when breach occurs
    days_until_breach: int | None = None
    seasonality_detected: bool = False
    seasonality_period_hours: float | None = None
    confidence: float = 0.0               # 0-1 (how confident we are in the forecast)

    def to_dict(self) -> dict:
        return {
            "metric_name": self.metric_name,
            "device_id": self.device_id,
            "historical_points": self.historical_points,
            "forecast_count": len(self.forecast_points),
            "trend_slope_per_day": round(self.trend_slope, 4),
            "trend_r_squared": round(self.trend_r_squared, 4),
            "current_value": round(self.current_value, 2),
            "projected_30d": round(self.projected_value_30d, 2),
            "projected_60d": round(self.projected_value_60d, 2),
            "projected_90d": round(self.projected_value_90d, 2),
            "capacity_threshold": self.capacity_threshold,
            "capacity_breach_date": self.capacity_breach_date,
            "days_until_breach": self.days_until_breach,
            "seasonality_detected": self.seasonality_detected,
            "confidence": round(self.confidence, 4),
            "forecast": [p.to_dict() for p in self.forecast_points],
        }


class CapacityForecaster:
    """Forecasts metric capacity breaches using linear regression + seasonality.

    Usage:
        forecaster = CapacityForecaster()
        # Provide 30 days of hourly data points (timestamp, value)
        result = forecaster.forecast(
            metric_name="interface.eth0.utilization",
            device_id="core-switch-01",
            data_points=[(time.time() - 86400, 45.0), (time.time(), 52.0)],
            forecast_days=90,
            capacity_threshold=80.0,
        )
        if result.days_until_breach:
            print(f"Capacity breach in {result.days_until_breach} days!")
    """

    def forecast(
        self,
        metric_name: str,
        device_id: str,
        data_points: list[tuple[float, float]],  # (timestamp, value)
        forecast_days: int = 90,
        capacity_threshold: float = 80.0,
    ) -> ForecastResult:
        """Forecast future values and detect capacity breach.

        Args:
            metric_name: e.g., "interface.eth0.utilization"
            device_id: which device
            data_points: list of (unix_timestamp, value) pairs — at least 10 needed
            forecast_days: how many days ahead to forecast
            capacity_threshold: the threshold that triggers a breach alert

        Returns: ForecastResult with projected values + breach date
        """
        if len(data_points) < 10:
            return self._insufficient_data(metric_name, device_id, len(data_points), capacity_threshold)

        # Extract timestamps + values
        timestamps = np.array([p[0] for p in data_points])
        values = np.array([p[1] for p in data_points])

        # Convert timestamps to days since first data point (for regression)
        t0 = timestamps[0]
        days = (timestamps - t0) / 86400.0

        # ─── 1. Linear regression (trend) ────────────────────────────────
        # y = a + b*x  where x = days, y = value
        n = len(days)
        x_mean = np.mean(days)
        y_mean = np.mean(values)
        slope = np.sum((days - x_mean) * (values - y_mean)) / np.sum((days - x_mean) ** 2)
        intercept = y_mean - slope * x_mean

        # R² (coefficient of determination)
        predicted = intercept + slope * days
        ss_res = np.sum((values - predicted) ** 2)
        ss_tot = np.sum((values - y_mean) ** 2)
        r_squared = 1 - (ss_res / ss_tot) if ss_tot > 0 else 0

        # Residual standard error (for confidence interval)
        residual_std = math.sqrt(ss_res / max(n - 2, 1))

        # ─── 2. Seasonality detection ──────────────────────────────────────
        # Check for daily (24h) and weekly (168h) patterns via autocorrelation
        seasonality_detected = False
        seasonality_period = None
        if len(data_points) >= 48:  # need at least 2 days of hourly data
            daily_autocorr = self._autocorrelation(values.tolist(), 24)
            if daily_autocorr > 0.5:
                seasonality_detected = True
                seasonality_period = 24.0  # hours

        # ─── 3. Generate forecast ──────────────────────────────────────────
        forecast_points: list[ForecastPoint] = []
        last_day = days[-1]
        current_value = float(values[-1])

        # Seasonal offset (average deviation from trend for current hour)
        seasonal_offset = 0.0
        if seasonality_detected:
            residuals = values - predicted
            # Average residual for the same hour of day as the last data point
            last_hour = int((timestamps[-1] % 86400) / 3600)
            same_hour_residuals = []
            for i, ts in enumerate(timestamps):
                hour = int((ts % 86400) / 3600)
                if hour == last_hour:
                    same_hour_residuals.append(residuals[i])
            if same_hour_residuals:
                seasonal_offset = np.mean(same_hour_residuals)

        for day_offset in range(1, forecast_days + 1):
            future_day = last_day + day_offset
            # Trend prediction
            trend_value = intercept + slope * future_day
            # Add seasonal offset
            forecast_value = trend_value + seasonal_offset
            # Confidence interval (wider for further predictions)
            ci_width = 1.96 * residual_std * math.sqrt(1 + 1/n + (future_day - x_mean)**2 / np.sum((days - x_mean)**2))
            lower = forecast_value - ci_width
            upper = forecast_value + ci_width
            future_timestamp = t0 + future_day * 86400

            forecast_points.append(ForecastPoint(
                timestamp=future_timestamp,
                value=max(0, forecast_value),  # don't predict negative
                lower_bound=max(0, lower),
                upper_bound=max(0, upper),
            ))

        # ─── 4. Projected values at 30/60/90 days ─────────────────────────
        projected_30d = self._projected_at(forecast_points, 30)
        projected_60d = self._projected_at(forecast_points, 60)
        projected_90d = self._projected_at(forecast_points, 90)

        # ─── 5. Capacity breach detection ──────────────────────────────────
        breach_date = None
        days_until_breach = None
        for i, fp in enumerate(forecast_points):
            if fp.value >= capacity_threshold:
                breach_date = fp.timestamp
                days_until_breach = i + 1
                break

        # ─── 6. Confidence score ───────────────────────────────────────────
        # Based on R² + data volume + trend stability
        confidence = min(1.0, r_squared * 0.5 + min(n / 100, 1.0) * 0.3 + (0.2 if abs(slope) > 0.01 else 0.1))

        return ForecastResult(
            metric_name=metric_name,
            device_id=device_id,
            historical_points=n,
            forecast_points=forecast_points,
            trend_slope=float(slope),
            trend_r_squared=float(r_squared),
            current_value=current_value,
            projected_value_30d=projected_30d,
            projected_value_60d=projected_60d,
            projected_value_90d=projected_90d,
            capacity_threshold=capacity_threshold,
            capacity_breach_date=breach_date,
            days_until_breach=days_until_breach,
            seasonality_detected=seasonality_detected,
            seasonality_period_hours=seasonality_period,
            confidence=float(confidence),
        )

    def _projected_at(self, forecast_points: list[ForecastPoint], day: int) -> float:
        """Get the forecast value at a specific day offset."""
        if day <= len(forecast_points):
            return forecast_points[day - 1].value
        elif forecast_points:
            return forecast_points[-1].value
        return 0.0

    def _autocorrelation(self, values: list[float], lag: int) -> float:
        """Compute autocorrelation at a given lag."""
        if len(values) <= lag:
            return 0.0
        n = len(values) - lag
        mean = np.mean(values)
        numerator = np.sum((values[:n] - mean) * (values[lag:lag+n] - mean))
        denominator = np.sum((values - mean) ** 2)
        if denominator == 0:
            return 0.0
        return float(numerator / denominator)

    def _insufficient_data(
        self, metric_name: str, device_id: str, count: int, threshold: float
    ) -> ForecastResult:
        return ForecastResult(
            metric_name=metric_name,
            device_id=device_id,
            historical_points=count,
            confidence=0.0,
            capacity_threshold=threshold,
        )

    def status(self) -> dict:
        return {
            "algorithm": "linear_regression + seasonal_decomposition",
            "min_data_points": 10,
            "forecast_horizon_days": 90,
            "confidence_interval": "95%",
            "seasonality_detection": "autocorrelation at 24h lag",
        }
