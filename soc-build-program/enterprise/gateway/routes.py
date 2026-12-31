"""enterprise.gateway.routes — Enterprise REST endpoints.

Endpoints:
  POST /v1/reports/generate          — generate PDF/CSV on demand
  GET  /v1/reports                    — list generated reports
  GET  /v1/reports/{id}/download     — download report file
  GET  /v1/compliance/templates       — list compliance frameworks
  GET  /v1/compliance/{framework}     — compliance status for a framework
  POST /v1/compliance/{framework}/gap — run gap analysis
  GET  /v1/audit/log                  — query audit log
  GET  /v1/audit/verify              — verify hash chain integrity
  GET  /v1/auth/saml/metadata         — SAML SP metadata XML
  POST /v1/auth/ldap/bind            — LDAP/AD authentication
  GET  /v1/auth/status                — auth adapter status
"""
from __future__ import annotations

from fastapi import APIRouter, FastAPI, HTTPException, Query, Response
from pydantic import BaseModel, Field
from pathlib import Path

from ..reporting.generator import ReportGenerator
from ..compliance.gap_analyzer import GapAnalyzer
from ..compliance.templates import list_frameworks, get_framework_template
from ..audit.manager import AuditLogManager
from ..sso.saml_adapter import SAMLAdapter, SAMLConfig
from ..sso.ldap_adapter import LDAPAdapter, LDAPConfig
from ..sso.roles import Role, ROLE_PERMISSIONS, has_permission


class GenerateReportRequest(BaseModel):
    framework: str = Field(..., description="soc2 | iso27001 | nist800-53")
    format: str = Field("pdf", description="pdf | csv")
    period_start: str = Field(..., description="ISO date (e.g., 2026-10-01)")
    period_end: str = Field(..., description="ISO date (e.g., 2026-12-31)")
    customer_name: str = Field("", description="Customer name for cover page")
    kpis: list[dict] = Field(default_factory=list)
    incidents: list[dict] = Field(default_factory=list)
    compliance_evidence: list[dict] = Field(default_factory=list)


class LDAPBindRequest(BaseModel):
    username: str
    password: str


def register_enterprise_routes(
    app: FastAPI,
    report_generator: ReportGenerator | None = None,
    gap_analyzer: GapAnalyzer | None = None,
    audit_manager: AuditLogManager | None = None,
    saml_adapter: SAMLAdapter | None = None,
    ldap_adapter: LDAPAdapter | None = None,
) -> None:
    """Register enterprise routes on an existing FastAPI app."""

    if report_generator is None:
        report_generator = ReportGenerator()
    if gap_analyzer is None:
        gap_analyzer = GapAnalyzer()
    if audit_manager is None:
        audit_manager = AuditLogManager()
    if saml_adapter is None:
        saml_adapter = SAMLAdapter(SAMLConfig())
    if ldap_adapter is None:
        ldap_adapter = LDAPAdapter(LDAPConfig())

    # ─── Report endpoints ────────────────────────────────────────────────
    @app.post("/v1/reports/generate")
    async def generate_report(req: GenerateReportRequest) -> dict:
        """Generate a PDF or CSV report on demand."""
        # Generate the report
        report = report_generator.generate(
            framework=req.framework,
            fmt=req.format,
            period_start=req.period_start,
            period_end=req.period_end,
            customer_name=req.customer_name,
            kpis=req.kpis,
            incidents=req.incidents,
            compliance_evidence=req.compliance_evidence,
        )
        # Record in audit log
        await audit_manager.record(
            actor="api",  # in production, this would be the authenticated user
            action="REPORT_GENERATE",
            resource=report.report_id,
            details={"framework": req.framework, "format": req.format},
        )
        return report.to_dict()

    @app.get("/v1/reports")
    async def list_reports(limit: int = Query(50, ge=1, le=200)) -> dict:
        reports = report_generator.list_reports(limit=limit)
        return {"count": len(reports), "reports": reports}

    @app.get("/v1/reports/{report_id}/download")
    async def download_report(report_id: str) -> Response:
        file_path = report_generator.get_report_file(report_id)
        if file_path is None or not file_path.exists():
            raise HTTPException(404, f"Report {report_id} not found")
        # Record download in audit log
        await audit_manager.record(
            actor="api",
            action="REPORT_DOWNLOAD",
            resource=report_id,
        )
        media_type = "application/pdf" if file_path.suffix == ".pdf" else "text/csv"
        return Response(
            content=file_path.read_bytes(),
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename={file_path.name}"},
        )

    # ─── Compliance endpoints ────────────────────────────────────────────
    @app.get("/v1/compliance/templates")
    async def list_compliance_templates() -> dict:
        frameworks = list_frameworks()
        return {"count": len(frameworks), "frameworks": frameworks}

    @app.get("/v1/compliance/{framework}")
    async def get_compliance_status(framework: str) -> dict:
        template = get_framework_template(framework)
        if not template.get("controls"):
            raise HTTPException(404, f"Framework {framework} not found")
        return {
            "framework": framework,
            "full_name": template["full_name"],
            "control_count": len(template["controls"]),
            "controls": template["controls"],
        }

    @app.post("/v1/compliance/{framework}/gap")
    async def run_gap_analysis(framework: str) -> dict:
        result = gap_analyzer.analyze(framework)
        return result.to_dict()

    # ─── Audit endpoints ─────────────────────────────────────────────────
    @app.get("/v1/audit/log")
    async def query_audit_log(
        actor: str | None = None,
        action: str | None = None,
        since: str | None = None,
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        entries = await audit_manager.query(
            actor=actor, action=action, since=since, limit=limit
        )
        return {"count": len(entries), "entries": entries}

    @app.get("/v1/audit/verify")
    async def verify_audit_chain() -> dict:
        verification = await audit_manager.verify_chain()
        return verification.to_dict()

    # ─── Auth endpoints ──────────────────────────────────────────────────
    @app.get("/v1/auth/saml/metadata")
    async def saml_metadata() -> Response:
        """SAML 2.0 SP metadata XML for IdP configuration."""
        xml = saml_adapter.generate_metadata()
        return Response(content=xml, media_type="application/xml")

    @app.get("/v1/auth/saml/status")
    async def saml_status() -> dict:
        return saml_adapter.status()

    @app.post("/v1/auth/ldap/bind")
    async def ldap_bind(req: LDAPBindRequest) -> dict:
        """LDAP/AD authentication. Returns user info + role on success."""
        user = ldap_adapter.authenticate(req.username, req.password)
        if user is None:
            await audit_manager.record(
                actor=req.username,
                action="LOGIN",
                result="failure",
                details={"method": "ldap", "reason": "invalid credentials"},
            )
            raise HTTPException(401, "LDAP authentication failed")
        await audit_manager.record(
            actor=user.username,
            action="LOGIN",
            result="success",
            details={"method": "ldap", "role": user.role.value, "groups": user.groups},
        )
        return {
            "authenticated": True,
            "username": user.username,
            "email": user.email,
            "display_name": user.display_name,
            "role": user.role.value,
            "groups": user.groups,
        }

    @app.get("/v1/auth/status")
    async def auth_status() -> dict:
        return {
            "saml": saml_adapter.status(),
            "ldap": ldap_adapter.status(),
            "oidc": {"available": True, "configured": True},  # Phase 1
            "roles": [r.value for r in Role],
        }


def create_enterprise_app(
    report_generator: ReportGenerator | None = None,
    gap_analyzer: GapAnalyzer | None = None,
    audit_manager: AuditLogManager | None = None,
    saml_adapter: SAMLAdapter | None = None,
    ldap_adapter: LDAPAdapter | None = None,
) -> FastAPI:
    """Create a standalone FastAPI app with only enterprise routes."""
    app = FastAPI(
        title="SOC Enterprise API",
        description="Enterprise endpoints: reports, compliance, audit, SSO",
        version="4.0.0",
    )
    register_enterprise_routes(
        app, report_generator, gap_analyzer, audit_manager, saml_adapter, ldap_adapter
    )
    return app
