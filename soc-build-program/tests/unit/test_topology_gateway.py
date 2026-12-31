"""tests.unit.test_topology_gateway — Topology REST API tests (using FastAPI TestClient)."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from discovery.gateway.routes import create_topology_app
from discovery.storage.storage import TopologyStorage
from discovery.topology.graph import TopologyGraph, DeviceNode, TopologyLink


@pytest.fixture
def mock_storage():
    """A MagicMock TopologyStorage that doesn't require a real DB."""
    storage = MagicMock(spec=TopologyStorage)
    storage.health = AsyncMock(return_value=True)
    storage.load_latest_graph = AsyncMock(return_value=None)
    storage.list_devices = AsyncMock(return_value=[])
    storage.get_device = AsyncMock(return_value=None)
    storage.list_changes = AsyncMock(return_value=[])
    storage.list_snapshots = AsyncMock(return_value=[])
    return storage


@pytest.fixture
def sample_graph() -> TopologyGraph:
    """A sample topology graph for tests."""
    g = TopologyGraph()
    g.add_device(DeviceNode(id="router1", hostname="core-router", ip_address="10.0.0.1", device_type="router", vendor="cisco"))
    g.add_device(DeviceNode(id="switch1", hostname="sw1", ip_address="10.0.0.2", device_type="switch", vendor="cisco"))
    g.add_link(TopologyLink(src_device_id="router1", dst_device_id="switch1", protocol="LLDP"))
    return g


@pytest_asyncio.fixture
async def client_with_mock_storage(mock_storage, sample_graph):
    """A test client with the mock storage returning the sample graph."""
    mock_storage.load_latest_graph = AsyncMock(return_value=sample_graph)
    app = create_topology_app(mock_storage)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client, mock_storage


@pytest.mark.asyncio
async def test_topology_health_endpoint(client_with_mock_storage):
    client, _ = client_with_mock_storage
    resp = await client.get("/v1/topology/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["storage_reachable"] is True


@pytest.mark.asyncio
async def test_topology_graph_cytoscape_format(client_with_mock_storage):
    client, _ = client_with_mock_storage
    resp = await client.get("/v1/topology/graph?format=cytoscape")
    assert resp.status_code == 200
    data = resp.json()
    assert "elements" in data
    assert "nodes" in data["elements"]
    assert "edges" in data["elements"]
    assert len(data["elements"]["nodes"]) == 2


@pytest.mark.asyncio
async def test_topology_graph_json_format(client_with_mock_storage):
    client, _ = client_with_mock_storage
    resp = await client.get("/v1/topology/graph?format=json")
    assert resp.status_code == 200
    data = resp.json()
    assert "device_count" in data
    assert "link_count" in data
    assert data["device_count"] == 2


@pytest.mark.asyncio
async def test_topology_graph_dot_format(client_with_mock_storage):
    client, _ = client_with_mock_storage
    resp = await client.get("/v1/topology/graph?format=dot")
    assert resp.status_code == 200
    data = resp.json()
    assert "format" in data
    assert data["format"] == "dot"
    assert "graph topology" in data["content"]


@pytest.mark.asyncio
async def test_topology_graph_404_when_no_snapshot(mock_storage):
    """If no graph exists, /v1/topology/graph should return 404."""
    mock_storage.load_latest_graph = AsyncMock(return_value=None)
    app = create_topology_app(mock_storage)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/v1/topology/graph")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_topology_devices_list(client_with_mock_storage, mock_storage):
    client, _ = client_with_mock_storage
    mock_storage.list_devices = AsyncMock(return_value=[
        {"id": "router1", "hostname": "core-router", "ip_address": "10.0.0.1", "device_type": "router"},
    ])
    resp = await client.get("/v1/topology/devices")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["devices"][0]["hostname"] == "core-router"


@pytest.mark.asyncio
async def test_topology_devices_with_filters(client_with_mock_storage, mock_storage):
    client, _ = client_with_mock_storage
    resp = await client.get("/v1/topology/devices?site_id=hq&device_type=router&limit=50")
    assert resp.status_code == 200
    # Verify the storage was called with the filter args
    mock_storage.list_devices.assert_called_once()
    args, kwargs = mock_storage.list_devices.call_args
    assert kwargs.get("site_id") == "hq"
    assert kwargs.get("device_type") == "router"


@pytest.mark.asyncio
async def test_topology_device_detail(client_with_mock_storage, mock_storage, sample_graph):
    client, _ = client_with_mock_storage
    mock_storage.get_device = AsyncMock(return_value={
        "id": "router1", "hostname": "core-router", "ip_address": "10.0.0.1", "device_type": "router",
    })
    resp = await client.get("/v1/topology/devices/router1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["device"]["hostname"] == "core-router"
    assert "neighbors" in data
    # router1 should have switch1 as a neighbor
    neighbor_ids = [n["id"] for n in data["neighbors"]]
    assert "switch1" in neighbor_ids


@pytest.mark.asyncio
async def test_topology_device_404(client_with_mock_storage, mock_storage):
    client, _ = client_with_mock_storage
    mock_storage.get_device = AsyncMock(return_value=None)
    resp = await client.get("/v1/topology/devices/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_topology_shortest_path(client_with_mock_storage):
    client, _ = client_with_mock_storage
    resp = await client.get("/v1/topology/paths?src=router1&dst=switch1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["path"] == ["router1", "switch1"]
    assert data["hops"] == 1


@pytest.mark.asyncio
async def test_topology_paths_404_when_no_path(client_with_mock_storage, sample_graph):
    """If no path exists, should return 404."""
    client, _ = client_with_mock_storage
    # Add an isolated device
    sample_graph.add_device(DeviceNode(id="isolated", hostname="iso", ip_address="10.0.0.99", device_type="server"))
    resp = await client.get("/v1/topology/paths?src=router1&dst=isolated")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_topology_blast_radius(client_with_mock_storage):
    client, _ = client_with_mock_storage
    resp = await client.get("/v1/topology/blast-radius/router1")
    assert resp.status_code == 200
    data = resp.json()
    assert data["failed_device"] == "router1"
    assert "affected_devices" in data
    assert "affected_device_count" in data


@pytest.mark.asyncio
async def test_topology_changes_endpoint(client_with_mock_storage, mock_storage):
    client, _ = client_with_mock_storage
    mock_storage.list_changes = AsyncMock(return_value=[
        {"change_type": "LINK_REMOVE", "device_id": None, "link_signature": "a->b:LLDP",
         "severity": "high", "detected_at": "2026-11-18T10:00:00Z"},
    ])
    resp = await client.get("/v1/topology/changes")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["changes"][0]["change_type"] == "LINK_REMOVE"


@pytest.mark.asyncio
async def test_topology_snapshots_list(client_with_mock_storage, mock_storage):
    client, _ = client_with_mock_storage
    mock_storage.list_snapshots = AsyncMock(return_value=[
        {"snapshot_id": 1, "taken_at": "2026-11-18T10:00:00Z", "device_count": 5, "link_count": 7},
    ])
    resp = await client.get("/v1/topology/snapshots")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["snapshots"][0]["device_count"] == 5


@pytest.mark.asyncio
async def test_topology_critical_chokepoints(client_with_mock_storage):
    """Endpoint should return list of critical chokepoints."""
    client, _ = client_with_mock_storage
    resp = await client.get("/v1/topology/critical-chokepoints")
    assert resp.status_code == 200
    data = resp.json()
    assert "chokepoints" in data
    assert "count" in data
