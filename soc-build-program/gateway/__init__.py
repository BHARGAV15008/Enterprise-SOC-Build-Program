"""gateway — Unified API gateway that merges all 5 separate FastAPI apps.

Mounts:
  Phase 1: ingestion gateway routes (/v1/ingest/*, /v1/probe/*, /v1/health, /v1/stats)
  Phase 2: topology routes (/v1/topology/*)
  Phase 3: AIOps routes (/v1/aiops/*)
  Phase 4: enterprise routes (/v1/reports/*, /v1/compliance/*, /v1/audit/*, /v1/auth/*)
  Phase 5: governance routes (/v1/tenants/*, /v1/credentials/*, /v1/incidents/*)
  Phase 6: new routes for notifications, forecasting, STP, drift, MSP
"""
from .unified import create_unified_app, app

__all__ = ["create_unified_app", "app"]
