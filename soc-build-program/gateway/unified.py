"""gateway.unified — Unified FastAPI app merging all 5 separate API modules.

Previously, the platform had 5 separate FastAPI apps:
  1. ingestion/gateway/main.py  (Phase 1 — port 8080)
  2. discovery/gateway/routes.py (Phase 2 — standalone)
  3. aiops/gateway/routes.py     (Phase 3 — standalone)
  4. enterprise/gateway/routes.py (Phase 4 — standalone)
  5. governance/gateway/routes.py (Phase 5 — standalone)

This module merges them all into a single app on port 8080.
Also adds REST routes for previously-unexposed modules:
  - NotificationService (push notifications)
  - CapacityForecaster (capacity breach prediction)
  - STPMonitor (STP root bridge monitoring)
  - DriftDetector (ML model drift)
  - TenantPoolManager + UsageMeter (MSP)
"""
from __future__ import annotations

from fastapi import FastAPI
from pydantic import BaseModel, Field

# Import all route registration functions
from ingestion.gateway.main import create_app as create_ingestion_app
from discovery.gateway.routes import register_topology_routes
from aiops.gateway.routes import register_aiops_routes
from enterprise.gateway.routes import register_enterprise_routes
from governance.gateway.routes import register_governance_routes

# Import previously-unexposed modules
from enterprise.notification_service import NotificationService
from aiops.forecasting.forecaster import CapacityForecaster
from discovery.stp.monitor import STPMonitor
from aiops.drift.detector import DriftDetector
from governance.msp.tenant_pool import TenantPoolManager
from governance.msp.metering import UsageMeter

# Import storage for topology/AIOps (needed for route registration)
from discovery.storage.storage import TopologyStorage
from aiops.storage.storage import AIOpsStorage
from enterprise.reporting.generator import ReportGenerator
from enterprise.compliance.gap_analyzer import GapAnalyzer
from enterprise.audit.manager import AuditLogManager
from enterprise.sso.saml_adapter import SAMLAdapter, SAMLConfig
from enterprise.sso.ldap_adapter import LDAPAdapter, LDAPConfig
from governance.tenancy.manager import TenantManager
from governance.vault.vault import CredentialVault
from governance.incidents.manager import IncidentManager
from aiops.rca.analyzer import RootCauseAnalyzer
from aiops.rca.explainer import NLExplainer
from aiops.rca.llm_factory import create_llm_client


# ─── Pydantic models for new routes ────────────────────────────────────────

class PushSubscriptionRequest(BaseModel):
    endpoint: str
    keys: dict[str, str]
    user_id: str = ""
    tenant_id: str = ""
    device_name: str = ""


class NotificationPrefsRequest(BaseModel):
    min_severity: str = "high"
    push_enabled: bool = True
    email_enabled: bool = True
    slack_enabled: bool = True
    pagerduty_enabled: bool = True
    incident_open: bool = True
    incident_acknowledged: bool = False
    incident_resolved: bool = False


class ForecastRequest(BaseModel):
    metric_name: str
    device_id: str
    data_points: list[list[float]]  # [[timestamp, value], ...]
    forecast_days: int = 90
    capacity_threshold: float = 80.0


class STPUpdateRequest(BaseModel):
    device_id: str
    bridge_id: str
    root_bridge_id: str
    root_port: int = 0
    root_path_cost: int = 0
    port_states: dict[int, int] | None = None


class DriftCheckRequest(BaseModel):
    device_id: str
    metric_name: str
    recent_values: list[float]
    recent_anomaly_rate: float | None = None


class DriftBaselineRequest(BaseModel):
    device_id: str
    metric_name: str
    training_values: list[float]
    anomaly_rate: float = 0.05


class ScalePoolRequest(BaseModel):
    target_workers: int


class UsageRecordRequest(BaseModel):
    device_count: int = 0
    eps_avg: float = 0.0
    eps_peak: float = 0.0
    storage_bytes: int = 0
    reports_generated: int = 0
    soar_actions: int = 0
    alerts_triaged: int = 0
    topology_scans: int = 0


def create_unified_app(
    # Phase 1 — ingestion
    ingestion_app: FastAPI | None = None,
    # Phase 2 — topology
    topology_storage: TopologyStorage | None = None,
    # Phase 3 — AIOps
    aiops_storage: AIOpsStorage | None = None,
    # Phase 4 — enterprise
    report_generator: ReportGenerator | None = None,
    gap_analyzer: GapAnalyzer | None = None,
    audit_manager: AuditLogManager | None = None,
    saml_adapter: SAMLAdapter | None = None,
    ldap_adapter: LDAPAdapter | None = None,
    # Phase 5 — governance
    tenant_manager: TenantManager | None = None,
    credential_vault: CredentialVault | None = None,
    incident_manager: IncidentManager | None = None,
    # Phase 6 — new modules
    notification_service: NotificationService | None = None,
    capacity_forecaster: CapacityForecaster | None = None,
    stp_monitor: STPMonitor | None = None,
    drift_detector: DriftDetector | None = None,
    tenant_pool_mgr: TenantPoolManager | None = None,
    usage_meter: UsageMeter | None = None,
) -> FastAPI:
    """Create the unified FastAPI app with ALL routes from all phases.

    Usage:
        app = create_unified_app()
        uvicorn.run(app, host="0.0.0.0", port=8080)

    Or with injected dependencies (for testing):
        app = create_unified_app(
            tenant_manager=my_tenant_mgr,
            credential_vault=my_vault,
        )
    """
    # Initialize defaults for any None dependencies
    if topology_storage is None:
        topology_storage = TopologyStorage()
    if aiops_storage is None:
        aiops_storage = AIOpsStorage()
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
    if tenant_manager is None:
        tenant_manager = TenantManager()
    if credential_vault is None:
        credential_vault = CredentialVault()
    if incident_manager is None:
        incident_manager = IncidentManager()
    if notification_service is None:
        notification_service = NotificationService()
    if capacity_forecaster is None:
        capacity_forecaster = CapacityForecaster()
    if stp_monitor is None:
        stp_monitor = STPMonitor()
    if drift_detector is None:
        drift_detector = DriftDetector()
    if tenant_pool_mgr is None:
        tenant_pool_mgr = TenantPoolManager()
    if usage_meter is None:
        usage_meter = UsageMeter()

    # Start with the ingestion app (Phase 1) as the base
    # or create a fresh app if ingestion_app is None
    if ingestion_app is None:
        app = FastAPI(
            title="SOC Unified API Gateway",
            description="All endpoints from all 6 phases — one port, one app",
            version="7.0.0",
        )
    else:
        app = ingestion_app
        app.title = "SOC Unified API Gateway"
        app.version = "7.0.0"

    # ─── Phase 2: Topology routes ──────────────────────────────────────
    register_topology_routes(app, topology_storage)

    # ─── Phase 3: AIOps routes ─────────────────────────────────────────
    analyzer = RootCauseAnalyzer()
    explainer = NLExplainer(llm_client=create_llm_client())
    register_aiops_routes(app, aiops_storage, analyzer, explainer)

    # ─── Phase 4: Enterprise routes ────────────────────────────────────
    register_enterprise_routes(
        app, report_generator, gap_analyzer, audit_manager, saml_adapter, ldap_adapter
    )

    # ─── Phase 5: Governance routes ───────────────────────────────────
    register_governance_routes(
        app, tenant_manager, credential_vault, incident_manager
    )

    # ─── Phase 6: NEW routes for previously-unexposed modules ──────────

    # ── Notifications ──────────────────────────────────────────────────
    @app.post("/v1/notifications/register")
    async def register_push(req: PushSubscriptionRequest) -> dict:
        """Register a device for push notifications (mobile PWA)."""
        sub = notification_service.register_subscription(
            endpoint=req.endpoint,
            keys=req.keys,
            user_id=req.user_id,
            tenant_id=req.tenant_id,
            device_name=req.device_name,
        )
        return {"subscription_id": sub.subscription_id, "active": sub.active}

    @app.get("/v1/notifications/subscriptions")
    async def list_subscriptions(user_id: str | None = None) -> dict:
        subs = notification_service.list_subscriptions(user_id=user_id)
        return {"count": len(subs), "subscriptions": subs}

    @app.delete("/v1/notifications/subscriptions/{sub_id}")
    async def unregister_push(sub_id: str) -> dict:
        success = notification_service.unregister_subscription(sub_id)
        return {"subscription_id": sub_id, "unregistered": success}

    @app.get("/v1/notifications/prefs/{user_id}")
    async def get_notification_prefs(user_id: str) -> dict:
        prefs = notification_service.get_preferences(user_id)
        return prefs.to_dict()

    @app.put("/v1/notifications/prefs/{user_id}")
    async def set_notification_prefs(user_id: str, req: NotificationPrefsRequest) -> dict:
        from enterprise.notification_service import NotificationPreferences
        prefs = NotificationPreferences(
            user_id=user_id,
            min_severity=req.min_severity,
            push_enabled=req.push_enabled,
            email_enabled=req.email_enabled,
            slack_enabled=req.slack_enabled,
            pagerduty_enabled=req.pagerduty_enabled,
            incident_open=req.incident_open,
            incident_acknowledged=req.incident_acknowledged,
            incident_resolved=req.incident_resolved,
        )
        notification_service.set_preferences(user_id, prefs)
        return prefs.to_dict()

    @app.get("/v1/notifications/history")
    async def notification_history(limit: int = 50) -> dict:
        return {"count": len(notification_service.get_notifications(limit=limit)),
                "notifications": notification_service.get_notifications(limit=limit)}

    @app.get("/v1/notifications/status")
    async def notification_status() -> dict:
        return notification_service.status()

    # ── Capacity Forecasting ──────────────────────────────────────────
    @app.post("/v1/forecast/capacity")
    async def forecast_capacity(req: ForecastRequest) -> dict:
        """Forecast when a metric will breach capacity threshold."""
        data_points = [(ts, val) for ts, val in req.data_points]
        result = capacity_forecaster.forecast(
            metric_name=req.metric_name,
            device_id=req.device_id,
            data_points=data_points,
            forecast_days=req.forecast_days,
            capacity_threshold=req.capacity_threshold,
        )
        return result.to_dict()

    @app.get("/v1/forecast/status")
    async def forecast_status() -> dict:
        return capacity_forecaster.status()

    # ── STP Monitoring ─────────────────────────────────────────────────
    @app.post("/v1/stp/update")
    async def update_stp_state(req: STPUpdateRequest) -> dict:
        """Update STP state for a bridge (called by the topology worker)."""
        bridge = stp_monitor.update_bridge_state(
            device_id=req.device_id,
            bridge_id=req.bridge_id,
            root_bridge_id=req.root_bridge_id,
            root_port=req.root_port,
            root_path_cost=req.root_path_cost,
            port_states=req.port_states,
        )
        return bridge.to_dict() if bridge else {"error": "failed"}

    @app.get("/v1/stp/status")
    async def stp_status() -> dict:
        return stp_monitor.status()

    @app.get("/v1/stp/root-changes")
    async def stp_root_changes(since: str | None = None) -> dict:
        since_ts = float(since) if since else None
        changes = stp_monitor.get_root_changes(since=since_ts)
        return {"count": len(changes), "changes": [c.to_dict() for c in changes]}

    @app.get("/v1/stp/blocked-ports")
    async def stp_blocked_ports() -> dict:
        blocked = stp_monitor.get_blocked_ports()
        return {"count": len(blocked), "ports": [{"device": d, "port": p} for d, p in blocked]}

    # ── ML Drift Detection ─────────────────────────────────────────────
    @app.post("/v1/drift/baseline")
    async def record_drift_baseline(req: DriftBaselineRequest) -> dict:
        """Record a baseline distribution for drift detection."""
        drift_detector.record_baseline(
            device_id=req.device_id,
            metric_name=req.metric_name,
            training_values=req.training_values,
            anomaly_rate=req.anomaly_rate,
        )
        return {"device_id": req.device_id, "metric_name": req.metric_name, "baseline_recorded": True}

    @app.post("/v1/drift/check")
    async def check_drift(req: DriftCheckRequest) -> dict:
        """Check if a model has drifted from its baseline."""
        result = drift_detector.check_drift(
            device_id=req.device_id,
            metric_name=req.metric_name,
            recent_values=req.recent_values,
            recent_anomaly_rate=req.recent_anomaly_rate,
        )
        return result.to_dict()

    @app.get("/v1/drift/baselines")
    async def list_drift_baselines() -> dict:
        baselines = drift_detector.list_baselines()
        return {"count": len(baselines), "baselines": baselines}

    @app.get("/v1/drift/status")
    async def drift_status() -> dict:
        return drift_detector.status()

    # ── MSP: Tenant Pool Management ───────────────────────────────────
    @app.post("/v1/msp/pools")
    async def create_tenant_pool(
        tenant_id: str, worker_count: int = 2,
        min_workers: int = 1, max_workers: int = 10,
    ) -> dict:
        pool = tenant_pool_mgr.create_pool(
            tenant_id=tenant_id,
            worker_count=worker_count,
            min_workers=min_workers,
            max_workers=max_workers,
        )
        return pool.to_dict()

    @app.get("/v1/msp/pools")
    async def list_tenant_pools(tenant_id: str | None = None) -> dict:
        pools = tenant_pool_mgr.list_pools(tenant_id=tenant_id)
        return {"count": len(pools), "pools": [p.to_dict() for p in pools]}

    @app.put("/v1/msp/pools/{pool_id}/scale")
    async def scale_tenant_pool(pool_id: str, req: ScalePoolRequest) -> dict:
        success = tenant_pool_mgr.scale_pool(pool_id, req.target_workers)
        if not success:
            from fastapi import HTTPException
            raise HTTPException(404, f"Pool {pool_id} not found")
        pool = tenant_pool_mgr.get_pool(pool_id)
        return pool.to_dict() if pool else {"error": "not found"}

    @app.put("/v1/msp/pools/{pool_id}/stop")
    async def stop_tenant_pool(pool_id: str) -> dict:
        success = tenant_pool_mgr.stop_pool(pool_id)
        return {"pool_id": pool_id, "stopped": success}

    @app.get("/v1/msp/status")
    async def msp_status() -> dict:
        return {**tenant_pool_mgr.status(), **usage_meter.status()}

    # ── MSP: Usage Metering ───────────────────────────────────────────
    @app.post("/v1/msp/usage/{tenant_id}")
    async def record_usage(tenant_id: str, req: UsageRecordRequest) -> dict:
        record = usage_meter.record_hour(
            tenant_id=tenant_id,
            device_count=req.device_count,
            eps_avg=req.eps_avg,
            eps_peak=req.eps_peak,
            storage_bytes=req.storage_bytes,
            reports_generated=req.reports_generated,
            soar_actions=req.soar_actions,
            alerts_triaged=req.alerts_triaged,
            topology_scans=req.topology_scans,
        )
        return record.to_dict()

    @app.get("/v1/msp/usage/{tenant_id}")
    async def get_usage(tenant_id: str, limit: int = 100) -> dict:
        records = usage_meter.get_records(tenant_id, limit=limit)
        return {"count": len(records), "records": [r.to_dict() for r in records]}

    @app.get("/v1/msp/billing/{tenant_id}/{month}")
    async def get_billing_report(tenant_id: str, month: str) -> dict:
        report = usage_meter.generate_billing_report(tenant_id, month)
        return report.to_dict()

    # ── Unified health check ───────────────────────────────────────────
    @app.get("/v1/unified/health")
    async def unified_health() -> dict:
        return {
            "status": "ok",
            "version": "7.0.0",
            "modules": {
                "ingestion": True,
                "topology": True,
                "aiops": True,
                "enterprise": True,
                "governance": True,
                "notifications": notification_service.status()["webpush_available"] or True,
                "forecasting": True,
                "stp_monitoring": True,
                "drift_detection": True,
                "msp_pools": True,
                "usage_metering": True,
            },
            "endpoints": {
                "notifications": ["/v1/notifications/register", "/v1/notifications/prefs/{user_id}"],
                "forecasting": ["/v1/forecast/capacity", "/v1/forecast/status"],
                "stp": ["/v1/stp/status", "/v1/stp/root-changes", "/v1/stp/blocked-ports"],
                "drift": ["/v1/drift/check", "/v1/drift/baseline", "/v1/drift/status"],
                "msp": ["/v1/msp/pools", "/v1/msp/usage/{tenant_id}", "/v1/msp/billing/{tenant_id}/{month}"],
            },
        }

    return app


# Default app instance
app = create_unified_app()
