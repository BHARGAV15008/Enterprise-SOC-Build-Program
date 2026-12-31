"""enterprise.sso — SAML 2.0 + OIDC + LDAP authentication adapters."""
from .saml_adapter import SAMLAdapter, SAMLConfig
from .ldap_adapter import LDAPAdapter, LDAPConfig
from .roles import Role, ROLE_PERMISSIONS, role_from_groups

__all__ = [
    "SAMLAdapter", "SAMLConfig",
    "LDAPAdapter", "LDAPConfig",
    "Role", "ROLE_PERMISSIONS", "role_from_groups",
]
