"""discovery.gateway.routes — Topology REST endpoints for FastAPI.

These routes can be:
  - Mounted as a sub-app on the existing Phase 1 gateway
  - OR added as a router to the existing app

For Phase 2 we mount as a sub-app for clean separation.
"""
from __future__ import annotations

from fastapi import APIRouter, FastAPI, HTTPException, Query
from typing import Any

from ..storage.storage import TopologyStorage


def register_topology_routes(app: FastAPI, storage: TopologyStorage) -> None:
    """Register topology routes on an existing FastAPI app."""

    @app.get("/v1/topology/health")
    async def topology_health() -> dict:
        healthy = await storage.health()
        return {"status": "ok" if healthy else "degraded", "storage_reachable": healthy}

    @app.get("/v1/topology/graph")
    async def get_graph(format: str = Query("cytoscape", regex="^(cytoscape|dot|json)$")) -> dict:
        """Get the latest topology graph."""
        graph = await storage.load_latest_graph()
        if graph is None:
            raise HTTPException(404, "No topology snapshots found")
        if format == "cytoscape":
            return graph.to_cytoscape()
        elif format == "dot":
            # Return DOT format for Graphviz
            lines = ["graph topology {"]
            for u, v, k, data in graph._graph.edges(keys=True, data=True):
                lines.append(f'  "{u}" -- "{v}" [label="{data.get("protocol", "")}"];')
            lines.append("}")
            return {"format": "dot", "content": "\n".join(lines)}
        else:  # json
            return graph.to_dict()

    @app.get("/v1/topology/devices")
    async def list_devices(
        site_id: str | None = None,
        device_type: str | None = None,
        vendor: str | None = None,
        limit: int = Query(1000, ge=1, le=10000),
    ) -> dict:
        devices = await storage.list_devices(site_id=site_id, device_type=device_type, limit=limit)
        # Filter by vendor in Python (DB-side filter would require index)
        if vendor:
            devices = [d for d in devices if d.get("vendor") == vendor]
        return {"count": len(devices), "devices": devices}

    @app.get("/v1/topology/devices/{device_id}")
    async def get_device(device_id: str) -> dict:
        device = await storage.get_device(device_id)
        if device is None:
            raise HTTPException(404, f"Device {device_id} not found")
        # Get neighbors from the latest graph
        graph = await storage.load_latest_graph()
        neighbors = []
        if graph:
            neighbors = [n.__dict__ if hasattr(n, "__dict__") else n for n in graph.get_neighbors(device_id)]
        return {"device": device, "neighbors": neighbors}

    @app.get("/v1/topology/paths")
    async def get_paths(
        src: str = Query(..., description="Source device ID"),
        dst: str = Query(..., description="Destination device ID"),
        all_paths: bool = Query(False, description="Return up to 5 alternative paths"),
    ) -> dict:
        graph = await storage.load_latest_graph()
        if graph is None:
            raise HTTPException(404, "No topology snapshots found")
        if src not in graph._graph or dst not in graph._graph:
            raise HTTPException(404, "Source or destination device not found in topology")
        if all_paths:
            paths = graph.all_paths(src, dst, max_paths=5)
            return {"paths": paths, "count": len(paths)}
        path = graph.shortest_path(src, dst)
        if path is None:
            raise HTTPException(404, f"No path found between {src} and {dst}")
        return {"path": path, "hops": len(path) - 1}

    @app.get("/v1/topology/blast-radius/{device_id}")
    async def get_blast_radius(device_id: str) -> dict:
        """Compute the blast radius if a device fails."""
        graph = await storage.load_latest_graph()
        if graph is None:
            raise HTTPException(404, "No topology snapshots found")
        if device_id not in graph._graph:
            raise HTTPException(404, f"Device {device_id} not found in topology")
        affected = graph.blast_radius(device_id)
        return {
            "failed_device": device_id,
            "affected_device_count": len(affected),
            "affected_devices": [
                {"id": d.id, "hostname": d.hostname, "ip_address": d.ip_address,
                 "device_type": d.device_type}
                for d in affected
            ],
        }

    @app.get("/v1/topology/changes")
    async def get_changes(
        since: str | None = None,
        change_type: str | None = None,
        severity: str | None = None,
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        changes = await storage.list_changes(
            since=since, change_type=change_type, severity=severity, limit=limit
        )
        return {"count": len(changes), "changes": changes}

    @app.get("/v1/topology/snapshots")
    async def list_snapshots(limit: int = Query(50, ge=1, le=500)) -> dict:
        snapshots = await storage.list_snapshots(limit=limit)
        return {"count": len(snapshots), "snapshots": snapshots}

    @app.get("/v1/topology/critical-chokepoints")
    async def get_critical_chokepoints() -> dict:
        """Identify devices with high betweenness centrality (single points of failure)."""
        graph = await storage.load_latest_graph()
        if graph is None:
            raise HTTPException(404, "No topology snapshots found")
        chokepoints = graph.critical_chokepoints()
        return {
            "chokepoints": chokepoints,
            "count": len(chokepoints),
        }


def create_topology_app(storage: TopologyStorage) -> FastAPI:
    """Create a standalone FastAPI app with only topology routes.

    Useful for testing the topology API in isolation.
    """
    app = FastAPI(
        title="SOC Topology API",
        description="Network topology query endpoints (Phase 2)",
        version="2.0.0",
    )
    register_topology_routes(app, storage)
    return app
