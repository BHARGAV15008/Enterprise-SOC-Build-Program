"""governance.gateway.routes — REST endpoints for multi-tenancy, credentials, incidents.

Endpoints:
  ── Tenants ──
  POST /v1/tenants                 — create a tenant
  GET  /v1/tenants                  — list tenants
  GET  /v1/tenants/{id}             — get tenant detail
  PUT  /v1/tenants/{id}/suspend     — suspend a tenant
  PUT  /v1/tenants/{id}/activate    — reactivate a tenant

  ── Credentials (NEVER returns secret values) ──
  POST /v1/credentials               — store a new credential (encrypted)
  GET  /v1/credentials                — list credential metadata (NO secrets)
  GET  /v1/credentials/{id}           — get credential metadata (NO secret)
  PUT  /v1/credentials/{id}           — update secret value
  DELETE /v1/credentials/{id}         — delete a credential
  GET  /v1/credentials/rotation-due   — credentials due for rotation

  ── Incidents ──
  GET  /v1/incidents                  — list incidents (filter by status/severity/tenant)
  GET  /v1/incidents/{id}             — get incident detail (with child alerts)
  POST /v1/incidents/{id}/acknowledge — acknowledge an incident
  POST /v1/incidents/{id}/resolve     — resolve an incident
  POST /v1/incidents/{id}/close       — close an incident
  GET  /v1/incidents/noise-reduction   — noise reduction stats
  GET  /v1/governance/health          — governance module status
"""
from __future__ import annotations

from fastapi import APIRouter, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from ..tenancy.manager import TenantManager, Tenant, TenantContext
from ..vault.vault import CredentialVault, CredentialType
from ..incidents.manager import IncidentManager, IncidentStatus, IncidentSeverity


# ─── Pydantic models ────────────────────────────────────────────────────────

class CreateTenantRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    tenant_type: str = Field("organization", pattern="^(organization|client|site)$")
    parent_tenant_id: str | None = None
    display_name: str = ""
    max_devices: int = Field(0, ge=0)
    max_users: int = Field(0, ge=0)
    metadata: dict = Field(default_factory=dict)


class StoreCredentialRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    cred_type: str = Field(..., description="snmp_v2c|snmp_v3|ssh_key|ssh_password|api_token|webhook_secret|db_password|custom")
    secret: str = Field(..., min_length=1, description="The plaintext secret to encrypt and store")
    tenant_id: str
    description: str = ""
    rotation_due_days: int | None = 90


class UpdateCredentialRequest(BaseModel):
    new_secret: str = Field(..., min_length=1)


class AcknowledgeRequest(BaseModel):
    acknowledged_by: str


class ResolveRequest(BaseModel):
    resolved_by: str
    resolution_note: str = ""


class CloseRequest(BaseModel):
    closed_by: str
    note: str = ""


def register_governance_routes(
    app: FastAPI,
    tenant_manager: TenantManager | None = None,
    credential_vault: CredentialVault | None = None,
    incident_manager: IncidentManager | None = None,
) -> None:
    """Register governance routes on an existing FastAPI app."""

    if tenant_manager is None:
        tenant_manager = TenantManager()
    if credential_vault is None:
        credential_vault = CredentialVault()
    if incident_manager is None:
        incident_manager = IncidentManager()

    # ─── Health ─────────────────────────────────────────────────────────
    @app.get("/v1/governance/health")
    async def governance_health() -> dict:
        return {
            "status": "ok",
            "tenants": tenant_manager.status(),
            "credentials": credential_vault.status(),
            "incidents": incident_manager.status(),
        }

    # ─── Tenant endpoints ──────────────────────────────────────────────
    @app.post("/v1/tenants")
    async def create_tenant(req: CreateTenantRequest) -> dict:
        tenant = tenant_manager.create_tenant(
            name=req.name,
            tenant_type=req.tenant_type,
            parent_tenant_id=req.parent_tenant_id,
            display_name=req.display_name,
            max_devices=req.max_devices,
            max_users=req.max_users,
            metadata=req.metadata,
        )
        return tenant.to_dict()

    @app.get("/v1/tenants")
    async def list_tenants(
        tenant_type: str | None = None,
        parent_id: str | None = None,
    ) -> dict:
        tenants = tenant_manager.list_tenants(parent_id=parent_id, tenant_type=tenant_type)
        return {"count": len(tenants), "tenants": [t.to_dict() for t in tenants]}

    @app.get("/v1/tenants/{tenant_id}")
    async def get_tenant(tenant_id: str) -> dict:
        tenant = tenant_manager.get_tenant(tenant_id)
        if tenant is None:
            raise HTTPException(404, f"Tenant {tenant_id} not found")
        return tenant.to_dict()

    @app.put("/v1/tenants/{tenant_id}/suspend")
    async def suspend_tenant(tenant_id: str) -> dict:
        success = tenant_manager.suspend_tenant(tenant_id)
        if not success:
            raise HTTPException(404, f"Tenant {tenant_id} not found")
        return {"tenant_id": tenant_id, "status": "suspended"}

    @app.put("/v1/tenants/{tenant_id}/activate")
    async def activate_tenant(tenant_id: str) -> dict:
        tenant = tenant_manager.get_tenant(tenant_id)
        if tenant is None:
            raise HTTPException(404, f"Tenant {tenant_id} not found")
        tenant.status = "active"
        tenant.updated_at = tenant_manager._tenants[tenant_id].updated_at
        return {"tenant_id": tenant_id, "status": "active"}

    # ─── Credential endpoints (NEVER return secret values) ─────────────
    @app.post("/v1/credentials")
    async def store_credential(req: StoreCredentialRequest) -> dict:
        """Store a new encrypted credential. Returns metadata ONLY (no secret)."""
        try:
            cred_type = CredentialType(req.cred_type)
        except ValueError:
            raise HTTPException(422, f"Invalid credential type: {req.cred_type}")
        cred_id = credential_vault.store(
            name=req.name,
            cred_type=cred_type,
            secret=req.secret,
            tenant_id=req.tenant_id,
            description=req.description,
            rotation_due_days=req.rotation_due_days,
        )
        return credential_vault.get_metadata(cred_id)

    @app.get("/v1/credentials")
    async def list_credentials(
        tenant_id: str | None = None,
        cred_type: str | None = None,
    ) -> dict:
        ct = CredentialType(cred_type) if cred_type else None
        creds = credential_vault.list_credentials(tenant_id=tenant_id, cred_type=ct)
        return {"count": len(creds), "credentials": creds}

    @app.get("/v1/credentials/{cred_id}")
    async def get_credential(cred_id: str) -> dict:
        """Get credential metadata. NEVER returns the secret value."""
        metadata = credential_vault.get_metadata(cred_id)
        if metadata is None:
            raise HTTPException(404, f"Credential {cred_id} not found")
        return metadata

    @app.put("/v1/credentials/{cred_id}")
    async def update_credential(cred_id: str, req: UpdateCredentialRequest) -> dict:
        success = credential_vault.update_secret(cred_id, req.new_secret)
        if not success:
            raise HTTPException(404, f"Credential {cred_id} not found")
        return credential_vault.get_metadata(cred_id)

    @app.delete("/v1/credentials/{cred_id}")
    async def delete_credential(cred_id: str) -> dict:
        success = credential_vault.delete(cred_id)
        if not success:
            raise HTTPException(404, f"Credential {cred_id} not found")
        return {"cred_id": cred_id, "deleted": True}

    @app.get("/v1/credentials/rotation-due")
    async def credentials_rotation_due() -> dict:
        due = credential_vault.check_rotation_due()
        return {"count": len(due), "credentials": due}

    # ─── Incident endpoints ────────────────────────────────────────────
    @app.get("/v1/incidents")
    async def list_incidents(
        status: str | None = None,
        severity: str | None = None,
        tenant_id: str | None = None,
        root_device: str | None = None,
        limit: int = Query(100, ge=1, le=500),
    ) -> dict:
        status_filter = IncidentStatus(status) if status else None
        incidents = incident_manager.list_incidents(
            status=status_filter, tenant_id=tenant_id, root_device=root_device, limit=limit
        )
        # Filter by severity if specified
        if severity:
            incidents = [i for i in incidents if i.severity.value == severity]
        return {"count": len(incidents), "incidents": [i.to_dict() for i in incidents]}

    @app.get("/v1/incidents/noise-reduction")
    async def noise_reduction_stats() -> dict:
        return incident_manager.get_noise_reduction_stats()

    @app.get("/v1/incidents/{incident_id}")
    async def get_incident(incident_id: str) -> dict:
        incident = incident_manager.get_incident(incident_id)
        if incident is None:
            raise HTTPException(404, f"Incident {incident_id} not found")
        return incident.to_dict()

    @app.post("/v1/incidents/{incident_id}/acknowledge")
    async def acknowledge_incident(incident_id: str, req: AcknowledgeRequest) -> dict:
        success = incident_manager.acknowledge(incident_id, req.acknowledged_by)
        if not success:
            raise HTTPException(400, f"Cannot acknowledge incident {incident_id}")
        return {"incident_id": incident_id, "status": "acknowledged"}

    @app.post("/v1/incidents/{incident_id}/resolve")
    async def resolve_incident(incident_id: str, req: ResolveRequest) -> dict:
        success = incident_manager.resolve(incident_id, req.resolved_by, req.resolution_note)
        if not success:
            raise HTTPException(400, f"Cannot resolve incident {incident_id}")
        return {"incident_id": incident_id, "status": "resolved"}

    @app.post("/v1/incidents/{incident_id}/close")
    async def close_incident(incident_id: str, req: CloseRequest) -> dict:
        success = incident_manager.close(incident_id, req.closed_by, req.note)
        if not success:
            raise HTTPException(400, f"Cannot close incident {incident_id}")
        return {"incident_id": incident_id, "status": "closed"}


def create_governance_app(
    tenant_manager: TenantManager | None = None,
    credential_vault: CredentialVault | None = None,
    incident_manager: IncidentManager | None = None,
) -> FastAPI:
    """Create a standalone FastAPI app with only governance routes."""
    app = FastAPI(
        title="SOC Governance API",
        description="Multi-tenancy, credential vault, incident management",
        version="5.0.0",
    )
    register_governance_routes(app, tenant_manager, credential_vault, incident_manager)
    return app
