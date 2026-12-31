"""discovery.gateway — Topology REST API endpoints.

Endpoints (added to the Phase 1 FastAPI gateway):
  GET  /v1/topology/graph                — full graph (Cytoscape JSON or DOT)
  GET  /v1/topology/devices              — list devices (filter by site/type/vendor)
  GET  /v1/topology/devices/{device_id}  — device detail + neighbors
  GET  /v1/topology/paths                — shortest path src=X&dst=Y
  GET  /v1/topology/blast-radius/{id}    — devices affected if this device fails
  GET  /v1/topology/changes              — recent topology changes
  GET  /v1/topology/snapshots            — historical snapshots
  GET  /v1/topology/health               — discovery worker status
"""
from .routes import register_topology_routes, create_topology_app

__all__ = ["register_topology_routes", "create_topology_app"]
