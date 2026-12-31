"""ingestion.gateway — FastAPI ingestion gateway with token auth, rate limiting, and circuit breaker."""
from .main import create_app, app

__all__ = ["create_app", "app"]
