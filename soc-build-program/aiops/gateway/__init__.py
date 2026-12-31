"""aiops.gateway — REST endpoints for AIOps queries."""
from .routes import register_aiops_routes, create_aiops_app

__all__ = ["register_aiops_routes", "create_aiops_app"]
