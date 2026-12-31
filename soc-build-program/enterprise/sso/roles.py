"""enterprise.sso.roles — Role-based access control.

Defines 4 roles with permission sets:
  - admin: full access
  - noc_operator: read + acknowledge + SOAR trigger + report generation
  - read_only_auditor: read-only dashboards + reports + audit log
  - probe: ingest-only (no UI access)
"""
from __future__ import annotations

from enum import Enum
from typing import Any


class Role(str, Enum):
    ADMIN = "admin"
    NOC_OPERATOR = "noc_operator"
    READ_ONLY_AUDITOR = "read_only_auditor"
    PROBE = "probe"


# Permission matrix: role → set of allowed actions
ROLE_PERMISSIONS: dict[Role, set[str]] = {
    Role.ADMIN: {
        # Everything
        "dashboard:view", "alert:read", "alert:acknowledge", "alert:close",
        "config:change", "report:generate", "report:download",
        "soar:execute", "topology:read", "aiops:read", "aiops:write",
        "audit:read", "audit:verify", "compliance:read", "compliance:gap",
        "user:manage", "probe:register",
    },
    Role.NOC_OPERATOR: {
        "dashboard:view", "alert:read", "alert:acknowledge", "alert:close",
        "report:generate", "report:download",
        "soar:execute", "topology:read", "aiops:read",
        "compliance:read",
    },
    Role.READ_ONLY_AUDITOR: {
        "dashboard:view", "alert:read",
        "report:download",
        "topology:read", "aiops:read",
        "audit:read", "audit:verify", "compliance:read", "compliance:gap",
    },
    Role.PROBE: {
        "ingest:metrics", "ingest:flows", "ingest:syslog",
    },
}


def role_from_groups(groups: list[str]) -> Role:
    """Map LDAP/SAML group memberships to an internal role.

    Convention:
      - CN=SOC-Admins → admin
      - CN=SOC-Operators → noc_operator
      - CN=SOC-Auditors → read_only_auditor
      - default → read_only_auditor (least privilege)
    """
    groups_lower = {g.lower() for g in groups}
    if any("admin" in g for g in groups_lower):
        return Role.ADMIN
    if any("operator" in g for g in groups_lower):
        return Role.NOC_OPERATOR
    if any("auditor" in g for g in groups_lower):
        return Role.READ_ONLY_AUDITOR
    return Role.READ_ONLY_AUDITOR  # default: least privilege


def has_permission(role: Role, action: str) -> bool:
    """Check if a role has a specific permission."""
    return action in ROLE_PERMISSIONS.get(role, set())
