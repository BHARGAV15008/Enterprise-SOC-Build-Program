"""aiops.forecasting — Time-series capacity forecasting for bandwidth planning.

Uses simple but effective statistical methods (no heavy ML deps):
  1. Linear regression (trend detection — is utilization growing?)
  2. Seasonal decomposition (daily/weekly patterns)
  3. 30/60/90-day projection (when will we hit capacity?)

Output: forecast values + confidence interval + capacity breach date.
"""
from .forecaster import CapacityForecaster, ForecastResult, ForecastPoint

__all__ = ["CapacityForecaster", "ForecastResult", "ForecastPoint"]
