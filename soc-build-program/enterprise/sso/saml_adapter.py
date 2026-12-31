"""enterprise.sso.saml_adapter — SAML 2.0 Service Provider adapter.

Provides:
  - SP metadata XML generation (for IdP configuration)
  - SAML assertion parsing (from IdP response)
  - Attribute → role mapping

Uses python3-saml (PySAML2) when available. Falls back to a stub
that returns error messages if PySAML2 isn't installed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .roles import Role, role_from_groups

# Check if PySAML2 is available
try:
    from saml2 import entity, md, BINDING_HTTP_POST
    from saml2.client import Saml2Client
    from saml2.config import Config as Saml2Config
    HAS_SAML = True
except ImportError:
    HAS_SAML = False


@dataclass
class SAMLConfig:
    """SAML 2.0 Service Provider configuration."""
    sp_entity_id: str = "https://soc.internal/saml/metadata"
    acs_url: str = "https://soc.internal/v1/auth/saml/acs"
    sp_x509_cert: str = ""              # SP public cert
    sp_private_key: str = ""            # SP private key
    idp_entity_id: str = ""            # IdP entity ID
    idp_sso_url: str = ""               # IdP SSO URL
    idp_x509_cert: str = ""             # IdP public cert
    organization_name: str = "SOC Operations Center"
    contact_email: str = "soc@customer.internal"


@dataclass
class SAMLAssertion:
    """Parsed SAML assertion."""
    user_id: str                        # nameID from the assertion
    email: str | None = None
    display_name: str | None = None
    groups: list[str] = field(default_factory=list)
    role: Role = Role.READ_ONLY_AUDITOR
    session_index: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)


class SAMLAdapter:
    """SAML 2.0 Service Provider adapter.

    Usage:
        adapter = SAMLAdapter(config)
        metadata_xml = adapter.generate_metadata()
        # Redirect user to IdP
        auth_url = adapter.initiate_sso(return_url="/dashboard")
        # On ACS callback:
        assertion = adapter.parse_assertion(saml_response)
        if assertion:
            user = create_session(assertion.user_id, assertion.role)
    """

    def __init__(self, config: SAMLConfig):
        self.config = config
        self._client: Any | None = None
        if HAS_SAML:
            self._init_client()

    def _init_client(self) -> None:
        """Initialize the PySAML2 client."""
        # In production, this would build a full Saml2Config from self.config
        # For now, we stub it — the real init requires cert/key files
        pass

    def generate_metadata(self) -> str:
        """Generate SP metadata XML for IdP configuration.

        Returns the metadata XML as a string.
        """
        cert_block = ""
        if self.config.sp_x509_cert:
            cert_block = f"""
        <ds:X509Certificate>{self.config.sp_x509_cert}</ds:X509Certificate>"""

        return f"""<?xml version="1.0" encoding="UTF-8"?>
<EntityDescriptor xmlns="urn:oasis:names:tc:SAML:2.0:metadata"
                  entityID="{self.config.sp_entity_id}">
  <SPSSODescriptor protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">
    <NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</NameIDFormat>
    <AssertionConsumerService index="0"
                             Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"
                             Location="{self.config.acs_url}"/>
    <Organization>
      <OrganizationName>{self.config.organization_name}</OrganizationName>
    </Organization>
    <ContactPerson contactType="technical">
      <EmailAddress>{self.config.contact_email}</EmailAddress>
    </ContactPerson>
  </SPSSODescriptor>
</EntityDescriptor>"""

    def initiate_sso(self, return_url: str = "/") -> str | None:
        """Initiate SSO — returns the IdP URL to redirect the user to.

        Returns None if SAML is not configured (fall back to OIDC).
        """
        if not HAS_SAML or not self.config.idp_sso_url:
            return None
        # In production, this would use PySAML2's authn_request
        # For now, return the IdP URL directly
        return f"{self.config.idp_sso_url}?ReturnTo={return_url}"

    def parse_assertion(self, saml_response: str) -> SAMLAssertion | None:
        """Parse a SAML response from the IdP.

        Returns a SAMLAssertion with user info + role, or None on failure.
        """
        if not HAS_SAML:
            return None
        # In production, this would use PySAML2 to parse the XML response
        # For now, return None (stub)
        return None

    def is_configured(self) -> bool:
        """Check if SAML is fully configured (certs + IdP URL)."""
        return bool(
            self.config.idp_sso_url and
            self.config.idp_x509_cert and
            self.config.sp_x509_cert and
            self.config.sp_private_key
        )

    def status(self) -> dict:
        return {
            "saml_available": HAS_SAML,
            "configured": self.is_configured(),
            "sp_entity_id": self.config.sp_entity_id,
            "acs_url": self.config.acs_url,
            "idp_entity_id": self.config.idp_entity_id,
            "idp_sso_url": self.config.idp_sso_url,
        }
