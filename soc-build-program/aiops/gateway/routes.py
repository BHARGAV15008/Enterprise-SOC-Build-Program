"""aiops.gateway.routes — AIOps REST endpoints.

Endpoints:
  GET  /v1/aiops/health              — AIOps worker status
  GET  /v1/aiops/anomalies            — recent anomaly detections
  GET  /v1/aiops/anomalies/{device}/{metric} — anomaly history for a metric
  GET  /v1/aiops/correlations         — correlated alert groups
  GET  /v1/aiops/correlations/{group_id} — correlation detail
  GET  /v1/aiops/rca                  — recent RCA reports
  GET  /v1/aiops/rca/{incident_id}   — RCA detail
  POST /v1/aiops/rca/ask              — NL root cause assistant
  GET  /v1/aiops/suppressed           — suppressed alerts
"""
from __future__ import annotations

from fastapi import APIRouter, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field

from ..storage.storage import AIOpsStorage
from ..rca.analyzer import RootCauseAnalyzer
from ..rca.explainer import NLExplainer
from ..rca.llm_client import RuleBasedLLMClient
from ..anomaly.detector import AnomalyDetector


class AskRequest(BaseModel):
    """Request body for the NL root cause assistant."""
    question: str = Field(..., description="Natural-language question (e.g., 'Why is server1 slow?')")
    affected_device_id: str | None = Field(None, description="Affected device ID (optional)")
    symptom: str = Field("alert", description="Symptom description")


def register_aiops_routes(app: FastAPI, storage: AIOpsStorage,
                          analyzer: RootCauseAnalyzer | None = None,
                          explainer: NLExplainer | None = None) -> None:
    """Register AIOps routes on an existing FastAPI app."""

    if analyzer is None:
        analyzer = RootCauseAnalyzer()
    if explainer is None:
        explainer = NLExplainer(llm_client=RuleBasedLLMClient())

    @app.get("/v1/aiops/health")
    async def aiops_health() -> dict:
        healthy = await storage.health()
        return {
            "status": "ok" if healthy else "degraded",
            "storage_reachable": healthy,
            "analyzer": analyzer.status(),
        }

    @app.get("/v1/aiops/anomalies")
    async def list_anomalies(
        device_id: str | None = None,
        metric_name: str | None = None,
        is_anomaly_only: bool = Query(True),
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        anomalies = await storage.list_anomalies(
            device_id=device_id, metric_name=metric_name,
            is_anomaly_only=is_anomaly_only, limit=limit
        )
        return {"count": len(anomalies), "anomalies": anomalies}

    @app.get("/v1/aiops/anomalies/{device_id}/{metric_name}")
    async def get_anomaly_history(
        device_id: str,
        metric_name: str,
        limit: int = Query(100, ge=1, le=1000),
    ) -> dict:
        anomalies = await storage.list_anomalies(
            device_id=device_id, metric_name=metric_name,
            is_anomaly_only=False, limit=limit
        )
        return {
            "device_id": device_id,
            "metric_name": metric_name,
            "count": len(anomalies),
            "anomalies": anomalies,
        }

    @app.get("/v1/aiops/correlations")
    async def list_correlations(
        status: str | None = None,
        root_device: str | None = None,
        limit: int = Query(50, ge=1, le=500),
    ) -> dict:
        correlations = await storage.list_correlations(
            status=status, root_device=root_device, limit=limit
        )
        return {"count": len(correlations), "correlations": correlations}

    @app.get("/v1/aiops/correlations/{group_id}")
    async def get_correlation(group_id: str) -> dict:
        correlations = await storage.list_correlations(limit=500)
        for c in correlations:
            if c.get("group_id") == group_id:
                return c
        raise HTTPException(404, f"Correlation group {group_id} not found")

    @app.get("/v1/aiops/rca")
    async def list_rcas(limit: int = Query(50, ge=1, le=500)) -> dict:
        rcas = await storage.list_rcas(limit=limit)
        return {"count": len(rcas), "rca_reports": rcas}

    @app.get("/v1/aiops/rca/{incident_id}")
    async def get_rca(incident_id: str) -> dict:
        rca = await storage.get_rca(incident_id)
        if rca is None:
            raise HTTPException(404, f"RCA {incident_id} not found")
        return rca

    @app.post("/v1/aiops/rca/ask")
    async def ask_root_cause(req: AskRequest) -> dict:
        """NL root cause assistant.

        Takes a natural-language question and returns an RCA-style explanation.
        """
        # Generate a mock RCA result (in production, this would use the analyzer
        # with real topology + anomaly + alert data)
        from ..rca.analyzer import RCAResult, RootCauseCandidate
        import time, uuid

        affected_device = req.affected_device_id or "unknown-device"
        rca = RCAResult(
            incident_id=f"rca-{uuid.uuid4().hex[:8]}",
            affected_device_id=affected_device,
            symptom=req.symptom,
            root_cause=RootCauseCandidate(
                device_id=affected_device,
                hostname=affected_device,
                score=0.75,
                anomaly_score=0.8,
                topology_distance=1,
            ),
            confidence=0.75,
            recommended_action="Investigate the affected device.",
        )

        # Generate NL explanation
        explanation = await explainer.answer_question(req.question, rca)

        # Persist the RCA
        rca.explanation = explanation.text
        try:
            await storage.record_rca(rca.to_dict())
        except Exception:
            pass  # persistence failure is non-fatal for the API

        return {
            "question": req.question,
            "explanation": explanation.to_dict(),
            "rca": rca.to_dict(),
        }

    @app.get("/v1/aiops/suppressed")
    async def list_suppressed(limit: int = Query(100, ge=1, le=1000)) -> dict:
        suppressed = await storage.list_suppressed(limit=limit)
        return {"count": len(suppressed), "suppressed_alerts": suppressed}


def create_aiops_app(storage: AIOpsStorage) -> FastAPI:
    """Create a standalone FastAPI app with only AIOps routes."""
    app = FastAPI(
        title="SOC AIOps API",
        description="AIOps endpoints: anomaly detection, correlation, RCA, suppression",
        version="3.0.0",
    )
    register_aiops_routes(app, storage)
    return app
