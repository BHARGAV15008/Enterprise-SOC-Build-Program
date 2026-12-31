"""governance.gateway — REST endpoints for tenancy, credentials, incidents."""
from .routes import register_governance_routes, create_governance_app

__all__ = ["register_governance_routes", "create_governance_app"]
