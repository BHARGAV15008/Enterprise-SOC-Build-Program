"""tests.unit.test_aiops_gateway — AIOps REST API tests."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from aiops.gateway.routes import create_aiops_app
from aiops.storage.storage import AIOpsStorage


@pytest.fixture
def mock_storage():
    storage = MagicMock(spec=AIOpsStorage)
    storage.health = AsyncMock(return_value=True)
    storage.list_anomalies = AsyncMock(return_value=[])
    storage.list_correlations = AsyncMock(return_value=[])
    storage.get_rca = AsyncMock(return_value=None)
    storage.list_rcas = AsyncMock(return_value=[])
    storage.list_suppressed = AsyncMock(return_value=[])
    storage.record_rca = AsyncMock(return_value=None)
    return storage


@pytest_asyncio.fixture
async def client(mock_storage):
    app = create_aiops_app(mock_storage)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c, mock_storage


@pytest.mark.asyncio
async def test_aiops_health(client):
    c, _ = client
    resp = await c.get("/v1/aiops/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["storage_reachable"] is True


@pytest.mark.asyncio
async def test_list_anomalies(client, mock_storage):
    mock_storage.list_anomalies = AsyncMock(return_value=[
        {"device_id": "sw1", "metric_name": "cpu", "score": 0.9, "is_anomaly": True},
    ])
    c, _ = client
    resp = await c.get("/v1/aiops/anomalies")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["anomalies"][0]["device_id"] == "sw1"


@pytest.mark.asyncio
async def test_get_anomaly_history(client, mock_storage):
    mock_storage.list_anomalies = AsyncMock(return_value=[
        {"device_id": "sw1", "metric_name": "cpu", "score": 0.5},
    ])
    c, _ = client
    resp = await c.get("/v1/aiops/anomalies/sw1/cpu")
    assert resp.status_code == 200
    data = resp.json()
    assert data["device_id"] == "sw1"
    assert data["metric_name"] == "cpu"
    assert data["count"] == 1


@pytest.mark.asyncio
async def test_list_correlations(client, mock_storage):
    mock_storage.list_correlations = AsyncMock(return_value=[
        {"group_id": "g1", "alert_count": 3, "correlation_score": 0.85},
    ])
    c, _ = client
    resp = await c.get("/v1/aiops/correlations")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["correlations"][0]["group_id"] == "g1"


@pytest.mark.asyncio
async def test_get_correlation_detail(client, mock_storage):
    mock_storage.list_correlations = AsyncMock(return_value=[
        {"group_id": "g1", "alert_count": 3, "correlation_score": 0.85, "member_alerts": []},
    ])
    c, _ = client
    resp = await c.get("/v1/aiops/correlations/g1")
    assert resp.status_code == 200
    assert resp.json()["group_id"] == "g1"


@pytest.mark.asyncio
async def test_get_correlation_404(client, mock_storage):
    mock_storage.list_correlations = AsyncMock(return_value=[])
    c, _ = client
    resp = await c.get("/v1/aiops/correlations/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_rcas(client, mock_storage):
    mock_storage.list_rcas = AsyncMock(return_value=[
        {"incident_id": "rca-1", "affected_device_id": "sw1", "confidence": 0.8},
    ])
    c, _ = client
    resp = await c.get("/v1/aiops/rca")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["rca_reports"][0]["incident_id"] == "rca-1"


@pytest.mark.asyncio
async def test_get_rca_detail(client, mock_storage):
    mock_storage.get_rca = AsyncMock(return_value={
        "incident_id": "rca-1", "affected_device_id": "sw1", "confidence": 0.85,
    })
    c, _ = client
    resp = await c.get("/v1/aiops/rca/rca-1")
    assert resp.status_code == 200
    assert resp.json()["incident_id"] == "rca-1"


@pytest.mark.asyncio
async def test_get_rca_404(client, mock_storage):
    mock_storage.get_rca = AsyncMock(return_value=None)
    c, _ = client
    resp = await c.get("/v1/aiops/rca/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_ask_root_cause(client, mock_storage):
    """The NL root cause assistant should generate an explanation."""
    c, _ = client
    resp = await c.post("/v1/aiops/rca/ask", json={
        "question": "Why is server1 slow?",
        "affected_device_id": "server1",
        "symptom": "slow response",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["question"] == "Why is server1 slow?"
    assert "explanation" in data
    assert "text" in data["explanation"]
    assert len(data["explanation"]["text"]) > 0


@pytest.mark.asyncio
async def test_list_suppressed(client, mock_storage):
    mock_storage.list_suppressed = AsyncMock(return_value=[
        {"alert_id": "a1", "device_id": "sw1", "suppressed_by": "core-switch-01"},
    ])
    c, _ = client
    resp = await c.get("/v1/aiops/suppressed")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    assert data["suppressed_alerts"][0]["alert_id"] == "a1"
