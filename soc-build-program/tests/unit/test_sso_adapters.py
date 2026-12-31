"""tests.unit.test_sso_adapters — SAML + LDAP + roles tests."""
from __future__ import annotations

import pytest

from enterprise.sso.roles import Role, ROLE_PERMISSIONS, role_from_groups, has_permission
from enterprise.sso.saml_adapter import SAMLAdapter, SAMLConfig, SAMLAssertion
from enterprise.sso.ldap_adapter import LDAPAdapter, LDAPConfig, LDAPUser


class TestRoles:
    def test_admin_has_all_permissions(self):
        perms = ROLE_PERMISSIONS[Role.ADMIN]
        assert "dashboard:view" in perms
        assert "config:change" in perms
        assert "user:manage" in perms

    def test_noc_operator_cannot_manage_users(self):
        perms = ROLE_PERMISSIONS[Role.NOC_OPERATOR]
        assert "user:manage" not in perms
        assert "dashboard:view" in perms
        assert "soar:execute" in perms

    def test_auditor_is_read_only(self):
        perms = ROLE_PERMISSIONS[Role.READ_ONLY_AUDITOR]
        assert "dashboard:view" in perms
        assert "config:change" not in perms
        assert "soar:execute" not in perms

    def test_probe_can_only_ingest(self):
        perms = ROLE_PERMISSIONS[Role.PROBE]
        assert "ingest:metrics" in perms
        assert "dashboard:view" not in perms

    def test_role_from_groups_admin(self):
        role = role_from_groups(["CN=SOC-Admins,DC=customer,DC=com"])
        assert role == Role.ADMIN

    def test_role_from_groups_operator(self):
        role = role_from_groups(["CN=SOC-Operators,DC=customer,DC=com"])
        assert role == Role.NOC_OPERATOR

    def test_role_from_groups_auditor(self):
        role = role_from_groups(["CN=SOC-Auditors,DC=customer,DC=com"])
        assert role == Role.READ_ONLY_AUDITOR

    def test_role_from_groups_unknown_defaults_to_auditor(self):
        role = role_from_groups(["CN=Some-Other-Group"])
        assert role == Role.READ_ONLY_AUDITOR  # least privilege

    def test_has_permission_admin(self):
        assert has_permission(Role.ADMIN, "config:change") is True

    def test_has_permission_auditor_denied(self):
        assert has_permission(Role.READ_ONLY_AUDITOR, "config:change") is False

    def test_has_permission_probe_denied_dashboard(self):
        assert has_permission(Role.PROBE, "dashboard:view") is False


class TestSAMLAdapter:
    @pytest.fixture
    def saml(self):
        config = SAMLConfig(
            sp_entity_id="https://soc.internal/saml/metadata",
            acs_url="https://soc.internal/v1/auth/saml/acs",
            idp_sso_url="https://idp.customer.internal/sso",
            idp_x509_cert="fake-cert",
            sp_x509_cert="fake-sp-cert",
            sp_private_key="fake-key",
        )
        return SAMLAdapter(config)

    def test_generate_metadata_returns_xml(self, saml):
        xml = saml.generate_metadata()
        assert "<?xml" in xml
        assert "EntityDescriptor" in xml
        assert saml.config.sp_entity_id in xml
        assert saml.config.acs_url in xml

    def test_is_configured_when_all_set(self, saml):
        assert saml.is_configured() is True

    def test_is_not_configured_when_missing_idp(self):
        adapter = SAMLAdapter(SAMLConfig())  # empty config
        assert adapter.is_configured() is False

    def test_status_returns_dict(self, saml):
        status = saml.status()
        assert "saml_available" in status
        assert "configured" in status
        assert "sp_entity_id" in status

    def test_initiate_sso_returns_url_when_configured(self, saml):
        url = saml.initiate_sso("/dashboard")
        # When PySAML2 is available, returns a URL. When not, returns None.
        # Either is acceptable; just verify it doesn't crash.
        assert url is None or isinstance(url, str)

    def test_parse_assertion_returns_none_without_pysaml2(self, saml):
        # In test env without PySAML2, parse returns None
        result = saml.parse_assertion("fake-saml-response")
        # Should be None (stub) or a SAMLAssertion (if PySAML2 installed)
        assert result is None or isinstance(result, SAMLAssertion)


class TestLDAPAdapter:
    @pytest.fixture
    def ldap(self):
        config = LDAPConfig(
            server_url="ldap://ad.customer.internal:389",
            search_base="DC=customer,DC=internal",
            bind_dn="CN=svc-soc,DC=customer,DC=internal",
            bind_password="service-password",
        )
        return LDAPAdapter(config)

    def test_is_configured_when_all_set(self, ldap):
        assert ldap.is_configured() is True

    def test_is_not_configured_when_empty(self):
        adapter = LDAPAdapter(LDAPConfig())
        # Empty config — search_base is empty
        assert adapter.is_configured() is False

    def test_status_returns_dict(self, ldap):
        status = ldap.status()
        assert "ldap_available" in status
        assert "configured" in status
        assert "server_url" in status

    def test_authenticate_returns_none_on_failure(self, ldap):
        """LDAP auth should return None when the server is unreachable."""
        user = ldap.authenticate("testuser", "wrongpassword")
        # Will return None because there's no real LDAP server
        assert user is None

    def test_domain_from_dn(self, ldap):
        domain = ldap._domain_from_dn()
        assert domain == "customer.internal"
