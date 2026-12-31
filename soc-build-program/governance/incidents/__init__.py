"""governance.incidents — Parent incident grouping from alert correlations.

When a core device fails, 50 downstream alerts fire. This module groups
them into a single Parent Incident with all downstream alerts linked.
The SOC sees ONE incident, not 50 alerts.
"""
from .manager import IncidentManager, ParentIncident, IncidentStatus, IncidentSeverity

__all__ = ["IncidentManager", "ParentIncident", "IncidentStatus", "IncidentSeverity"]
