"""tests.unit.test_governance_gateway — Governance REST API tests."""
from __future__ import annotations

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from governance.gateway.routes import create_governance_app
from governance.tenancy.manager import TenantManager
from governance.vault.vault import CredentialVault, CredentialType
from governance.incidents.manager import IncidentManager
from aiops.correlation.engine import AlertEvent, CorrelationGroup


@pytest_asyncio.fixture
async def client():
    """A test client with real (in-memory) governance services."""
    tenant_mgr = TenantManager()
    vault = CredentialVault()
    incident_mgr = IncidentManager()
    app = create_governance_app(tenant_mgr, vault, incident_mgr)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c, tenant_mgr, vault, incident_mgr


@pytest.mark.asyncio
async def test_governance_health(client):
    c, _, _, _ = client
    resp = await c.get("/v1/governance/health")
    assert resp.status_code == 200
    data = resp.json()
    assert "tenants" in data
    assert "credentials" in data
    assert "incidents" in data


# ─── Tenant endpoints ───────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_create_tenant(client):
    c, _, _, _ = client
    resp = await c.post("/v1/tenants", json={
        "name": "HSb HQ", "tenant_type": "site",
        "display_name": "HSb Headquarters",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "HSb HQ"
    assert data["tenant_type"] == "site"
    assert data["status"] == "active"


@pytest.mark.asyncio
async def test_list_tenants(client):
    c, _, _, _ = client
    await c.post("/v1/tenants", json={"name": "Org A", "tenant_type": "organization"})
    await c.post("/v1/tenants", json={"name": "Site B", "tenant_type": "site"})
    resp = await c.get("/v1/tenants")
    assert resp.status_code == 200
    assert resp.json()["count"] == 2


@pytest.mark.asyncio
async def test_get_tenant_detail(client):
    c, _, _, _ = client
    create_resp = await c.post("/v1/tenants", json={"name": "Test Org"})
    tenant_id = create_resp.json()["tenant_id"]
    resp = await c.get(f"/v1/tenants/{tenant_id}")
    assert resp.status_code == 200
    assert resp.json()["tenant_id"] == tenant_id


@pytest.mark.asyncio
async def test_get_nonexistent_tenant_404(client):
    c, _, _, _ = client
    resp = await c.get("/v1/tenants/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_suspend_tenant(client):
    c, _, _, _ = client
    create_resp = await c.post("/v1/tenants", json={"name": "To Suspend"})
    tenant_id = create_resp.json()["tenant_id"]
    resp = await c.put(f"/v1/tenants/{tenant_id}/suspend")
    assert resp.status_code == 200
    assert resp.json()["status"] == "suspended"


# ─── Credential endpoints ──────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_store_credential(client):
    c, _, _, _ = client
    # First create a tenant
    tenant_resp = await c.post("/v1/tenants", json={"name": "Org A"})
    tenant_id = tenant_resp.json()["tenant_id"]
    # Store a credential
    resp = await c.post("/v1/credentials", json={
        "name": "core-switch-snmp",
        "cred_type": "snmp_v2c",
        "secret": "readonly-community-string",
        "tenant_id": tenant_id,
        "description": "SNMP community for core switches",
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "core-switch-snmp"
    assert data["cred_type"] == "snmp_v2c"
    # CRITICAL: the secret value must NOT be in the response
    assert "readonly-community-string" not in resp.text
    assert "secret" not in data
    assert "encrypted_secret" not in data


@pytest.mark.asyncio
async def test_list_credentials_no_secrets(client):
    c, _, _, _ = client
    tenant_resp = await c.post("/v1/tenants", json={"name": "Org A"})
    tenant_id = tenant_resp.json()["tenant_id"]
    await c.post("/v1/credentials", json={
        "name": "cred1", "cred_type": "snmp_v2c",
        "secret": "super-secret-value", "tenant_id": tenant_id,
    })
    resp = await c.get("/v1/credentials")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 1
    # CRITICAL: secret value must NOT appear in the response
    assert "super-secret-value" not in resp.text


@pytest.mark.asyncio
async def test_get_credential_metadata_only(client):
    c, _, _, _ = client
    tenant_resp = await c.post("/v1/tenants", json={"name": "Org A"})
    tenant_id = tenant_resp.json()["tenant_id"]
    store_resp = await c.post("/v1/credentials", json={
        "name": "test-cred", "cred_type": "api_token",
        "secret": "tok-abc-123", "tenant_id": tenant_id,
    })
    cred_id = store_resp.json()["cred_id"]
    resp = await c.get(f"/v1/credentials/{cred_id}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["name"] == "test-cred"
    # CRITICAL: no secret value in response
    assert "tok-abc-123" not in resp.text
    assert "secret" not in data


@pytest.mark.asyncio
async def test_update_credential_secret(client):
    c, _, _, _ = client
    tenant_resp = await c.post("/v1/tenants", json={"name": "Org A"})
    tenant_id = tenant_resp.json()["tenant_id"]
    store_resp = await c.post("/v1/credentials", json={
        "name": "cred", "cred_type": "snmp_v2c",
        "secret": "old-secret", "tenant_id": tenant_id,
    })
    cred_id = store_resp.json()["cred_id"]
    resp = await c.put(f"/v1/credentials/{cred_id}", json={"new_secret": "new-secret"})
    assert resp.status_code == 200
    # Verify the hash changed (old vs new)
    old_hash = store_resp.json()["secret_hash_preview"]
    new_hash = resp.json()["secret_hash_preview"]
    assert old_hash != new_hash


@pytest.mark.asyncio
async def test_delete_credential(client):
    c, _, _, _ = client
    tenant_resp = await c.post("/v1/tenants", json={"name": "Org A"})
    tenant_id = tenant_resp.json()["tenant_id"]
    store_resp = await c.post("/v1/credentials", json={
        "name": "to-delete", "cred_type": "snmp_v2c",
        "secret": "secret", "tenant_id": tenant_id,
    })
    cred_id = store_resp.json()["cred_id"]
    resp = await c.delete(f"/v1/credentials/{cred_id}")
    assert resp.status_code == 200
    # Verify it's gone
    get_resp = await c.get(f"/v1/credentials/{cred_id}")
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_invalid_credential_type_422(client):
    c, _, _, _ = client
    resp = await c.post("/v1/credentials", json={
        "name": "test", "cred_type": "invalid_type",
        "secret": "secret", "tenant_id": "org-a",
    })
    assert resp.status_code == 422


# ─── Incident endpoints ─────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_list_incidents_empty(client):
    c, _, _, _ = client
    resp = await c.get("/v1/incidents")
    assert resp.status_code == 200
    assert resp.json()["count"] == 0


@pytest.mark.asyncio
async def test_incident_lifecycle(client):
    """Test full incident lifecycle: create → acknowledge → resolve → close."""
    c, _, _, incident_mgr = client
    # Create an incident via the manager (simulating a correlation group trigger)
    group = CorrelationGroup(group_id="grp-1")
    group.alerts = [
        AlertEvent(alert_id="a1", rule_id="WZ-S001", device_id="server1", severity="high"),
        AlertEvent(alert_id="a2", rule_id="WZ-S002", device_id="server2", severity="medium"),
    ]
    incident = incident_mgr.create_from_correlation(
        group=group, root_cause_device="core-sw",
        symptom="Device unreachable", tenant_id="org-a",
    )

    # List incidents — should see it
    resp = await c.get("/v1/incidents")
    assert resp.json()["count"] == 1

    # Get detail
    resp = await c.get(f"/v1/incidents/{incident.incident_id}")
    assert resp.status_code == 200
    assert resp.json()["child_alert_count"] == 2

    # Acknowledge
    resp = await c.post(f"/v1/incidents/{incident.incident_id}/acknowledge",
                        json={"acknowledged_by": "analyst1"})
    assert resp.status_code == 200

    # Resolve
    resp = await c.post(f"/v1/incidents/{incident.incident_id}/resolve",
                        json={"resolved_by": "analyst1", "resolution_note": "Fixed"})
    assert resp.status_code == 200

    # Close
    resp = await c.post(f"/v1/incidents/{incident.incident_id}/close",
                        json={"closed_by": "manager1", "note": "Post-incident review done"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_noise_reduction_stats(client):
    c, _, _, incident_mgr = client
    group = CorrelationGroup(group_id="grp-1")
    group.alerts = [AlertEvent(alert_id=f"a{i}", rule_id="WZ-S001", device_id=f"dev{i}") for i in range(5)]
    incident_mgr.create_from_correlation(
        group=group, root_cause_device="core-sw",
    )
    resp = await c.get("/v1/incidents/noise-reduction")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_incidents"] == 1
    assert data["total_child_alerts"] == 5
    assert data["noise_reduction_pct"] == 80.0


@pytest.mark.asyncio
async def test_get_nonexistent_incident_404(client):
    c, _, _, _ = client
    resp = await c.get("/v1/incidents/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_acknowledge_nonexistent_incident_400(client):
    c, _, _, _ = client
    resp = await c.post("/v1/incidents/nonexistent/acknowledge",
                        json={"acknowledged_by": "analyst1"})
    assert resp.status_code == 400
