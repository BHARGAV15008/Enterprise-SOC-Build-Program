"""tests.unit.test_enterprise_gateway — Enterprise REST API tests."""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from enterprise.gateway.routes import create_enterprise_app
from enterprise.reporting.generator import ReportGenerator
from enterprise.compliance.gap_analyzer import GapAnalyzer
from enterprise.audit.manager import AuditLogManager
from enterprise.sso.saml_adapter import SAMLAdapter, SAMLConfig
from enterprise.sso.ldap_adapter import LDAPAdapter, LDAPConfig


@pytest_asyncio.fixture
async def client(tmp_path):
    """A test client with real (in-memory) enterprise services."""
    report_gen = ReportGenerator(output_dir=str(tmp_path))
    gap_analyzer = GapAnalyzer()
    audit_mgr = AuditLogManager(storage=None)
    await audit_mgr.start()
    saml = SAMLAdapter(SAMLConfig(
        idp_sso_url="https://idp.test/sso",
        idp_x509_cert="cert",
        sp_x509_cert="sp-cert",
        sp_private_key="sp-key",
    ))
    ldap = LDAPAdapter(LDAPConfig(
        server_url="ldap://nonexistent.test:389",
        search_base="DC=test,DC=com",
    ))
    app = create_enterprise_app(report_gen, gap_analyzer, audit_mgr, saml, ldap)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c, audit_mgr
    await audit_mgr.record(actor="test", action="LOGOUT")


@pytest.mark.asyncio
async def test_generate_pdf_report(client):
    c, _ = client
    resp = await c.post("/v1/reports/generate", json={
        "framework": "soc2",
        "format": "pdf",
        "period_start": "2026-10-01",
        "period_end": "2026-12-31",
        "customer_name": "Test Customer",
        "kpis": [{"kpi": "MTTD", "target": "< 15 min", "actual": "8 min"}],
        "incidents": [{"date": "2026-11-15", "severity": "Critical",
                       "mitre": "T1003.001", "description": "Test incident", "status": "resolved"}],
        "compliance_evidence": [{"control_id": "CC7.1", "control_name": "Monitoring",
                                 "status": "satisfied", "evidence": "MITRE 100%"}],
    })
    assert resp.status_code == 200
    data = resp.json()
    assert data["framework"] == "soc2"
    assert data["format"] == "pdf"
    assert data["file_size"] > 0
    assert data["checksum"] != ""
    assert data["status"] == "completed"


@pytest.mark.asyncio
async def test_generate_csv_report(client):
    c, _ = client
    resp = await c.post("/v1/reports/generate", json={
        "framework": "iso27001",
        "format": "csv",
        "period_start": "2026-10-01",
        "period_end": "2026-12-31",
    })
    assert resp.status_code == 200
    assert resp.json()["format"] == "csv"


@pytest.mark.asyncio
async def test_list_reports(client):
    c, _ = client
    # Generate a report first
    await c.post("/v1/reports/generate", json={
        "framework": "soc2", "format": "pdf",
        "period_start": "2026-10-01", "period_end": "2026-12-31",
    })
    resp = await c.get("/v1/reports")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] >= 1


@pytest.mark.asyncio
async def test_download_report(client):
    c, _ = client
    # Generate a report
    gen_resp = await c.post("/v1/reports/generate", json={
        "framework": "soc2", "format": "pdf",
        "period_start": "2026-10-01", "period_end": "2026-12-31",
    })
    report_id = gen_resp.json()["report_id"]
    # Download it
    resp = await c.get(f"/v1/reports/{report_id}/download")
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/pdf"
    assert len(resp.content) > 0


@pytest.mark.asyncio
async def test_download_nonexistent_report_404(client):
    c, _ = client
    resp = await c.get("/v1/reports/nonexistent-id/download")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_list_compliance_templates(client):
    c, _ = client
    resp = await c.get("/v1/compliance/templates")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] == 3
    names = [f["name"] for f in data["frameworks"]]
    assert "soc2" in names


@pytest.mark.asyncio
async def test_get_compliance_status(client):
    c, _ = client
    resp = await c.get("/v1/compliance/soc2")
    assert resp.status_code == 200
    data = resp.json()
    assert data["framework"] == "soc2"
    assert data["control_count"] > 0


@pytest.mark.asyncio
async def test_get_compliance_unknown_404(client):
    c, _ = client
    resp = await c.get("/v1/compliance/nonexistent")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_run_gap_analysis(client):
    c, _ = client
    resp = await c.post("/v1/compliance/soc2/gap")
    assert resp.status_code == 200
    data = resp.json()
    assert data["framework"] == "soc2"
    assert data["total_controls"] > 0
    assert data["satisfied"] > 0
    assert data["compliance_pct"] == 100.0


@pytest.mark.asyncio
async def test_query_audit_log(client):
    c, audit_mgr = client
    # Record some audit entries
    await audit_mgr.record(actor="admin", action="LOGIN")
    await audit_mgr.record(actor="user1", action="CONFIG_CHANGE")
    resp = await c.get("/v1/audit/log")
    assert resp.status_code == 200
    data = resp.json()
    assert data["count"] >= 2


@pytest.mark.asyncio
async def test_verify_audit_chain(client):
    c, audit_mgr = client
    await audit_mgr.record(actor="admin", action="LOGIN")
    resp = await c.get("/v1/audit/verify")
    assert resp.status_code == 200
    data = resp.json()
    assert data["is_valid"] is True
    assert data["entry_count"] >= 1


@pytest.mark.asyncio
async def test_saml_metadata(client):
    c, _ = client
    resp = await c.get("/v1/auth/saml/metadata")
    assert resp.status_code == 200
    assert "xml" in resp.headers["content-type"]
    assert b"EntityDescriptor" in resp.content


@pytest.mark.asyncio
async def test_ldap_bind_failure(client):
    c, _ = client
    resp = await c.post("/v1/auth/ldap/bind", json={
        "username": "testuser", "password": "wrongpassword",
    })
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_auth_status(client):
    c, _ = client
    resp = await c.get("/v1/auth/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "saml" in data
    assert "ldap" in data
    assert "oidc" in data
    assert "roles" in data
    assert len(data["roles"]) == 4
