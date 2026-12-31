"""tests.unit.test_governance_vault — Encrypted credential vault tests."""
from __future__ import annotations

import os
import time

import pytest

from governance.vault.vault import CredentialVault, CredentialType, StoredCredential


@pytest.fixture
def vault():
    """A credential vault with a generated master key (for testing)."""
    return CredentialVault()


@pytest.fixture
def vault_with_key():
    """A vault with a known Fernet master key."""
    from cryptography.fernet import Fernet
    key = Fernet.generate_key().decode()
    return CredentialVault(master_key=key)


class TestCredentialStorage:
    def test_store_returns_cred_id(self, vault):
        cred_id = vault.store(
            name="switch-snmp",
            cred_type=CredentialType.SNMP_V2C,
            secret="readonly-community",
            tenant_id="org-a",
        )
        assert cred_id.startswith("cred-")

    def test_store_encrypts_secret(self, vault_with_key):
        """The stored encrypted_secret should NOT contain the plaintext."""
        secret = "my-super-secret-password"
        cred_id = vault_with_key.store(
            name="test", cred_type=CredentialType.SNMP_V3,
            secret=secret, tenant_id="org-a",
        )
        # Access the internal stored credential
        cred = vault_with_key._credentials[cred_id]
        # The encrypted blob should NOT contain the plaintext
        assert secret.encode() not in cred.encrypted_secret

    def test_retrieve_returns_plaintext(self, vault_with_key):
        """retrieve() should return the original plaintext secret."""
        secret = "readonly-community-string"
        cred_id = vault_with_key.store(
            name="sw1-snmp", cred_type=CredentialType.SNMP_V2C,
            secret=secret, tenant_id="org-a",
        )
        retrieved = vault_with_key.retrieve(cred_id, retrieved_by="poller-1")
        assert retrieved == secret

    def test_retrieve_nonexistent_returns_none(self, vault):
        assert vault.retrieve("nonexistent") is None

    def test_retrieve_updates_access_metadata(self, vault):
        cred_id = vault.store(
            name="test", cred_type=CredentialType.API_TOKEN,
            secret="tok-123", tenant_id="org-a",
        )
        vault.retrieve(cred_id, retrieved_by="worker-1")
        metadata = vault.get_metadata(cred_id)
        assert metadata["access_count"] == 1
        assert metadata["last_used_by"] == "worker-1"
        assert metadata["last_used_at"] is not None


class TestCredentialMetadata:
    def test_get_metadata_does_not_include_secret(self, vault):
        """get_metadata() must NEVER return the secret value."""
        cred_id = vault.store(
            name="test", cred_type=CredentialType.SSH_PASSWORD,
            secret="password123", tenant_id="org-a",
        )
        metadata = vault.get_metadata(cred_id)
        assert "password123" not in str(metadata)
        assert "encrypted_secret" not in metadata
        assert "secret" not in metadata
        assert metadata["name"] == "test"
        assert metadata["cred_type"] == "ssh_password"

    def test_get_metadata_includes_hash_preview(self, vault):
        cred_id = vault.store(
            name="test", cred_type=CredentialType.SNMP_V2C,
            secret="community", tenant_id="org-a",
        )
        metadata = vault.get_metadata(cred_id)
        assert "secret_hash_preview" in metadata
        assert metadata["secret_hash_preview"].endswith("...")

    def test_list_credentials_by_tenant(self, vault):
        vault.store(name="c1", cred_type=CredentialType.SNMP_V2C, secret="s1", tenant_id="org-a")
        vault.store(name="c2", cred_type=CredentialType.SNMP_V2C, secret="s2", tenant_id="org-b")
        creds_a = vault.list_credentials(tenant_id="org-a")
        creds_b = vault.list_credentials(tenant_id="org-b")
        assert len(creds_a) == 1
        assert len(creds_b) == 1
        assert creds_a[0]["name"] == "c1"

    def test_list_credentials_by_type(self, vault):
        vault.store(name="c1", cred_type=CredentialType.SNMP_V2C, secret="s1", tenant_id="org-a")
        vault.store(name="c2", cred_type=CredentialType.SSH_KEY, secret="s2", tenant_id="org-a")
        snmp_creds = vault.list_credentials(cred_type=CredentialType.SNMP_V2C)
        ssh_creds = vault.list_credentials(cred_type=CredentialType.SSH_KEY)
        assert len(snmp_creds) == 1
        assert len(ssh_creds) == 1


class TestCredentialUpdate:
    def test_update_secret_changes_hash(self, vault):
        cred_id = vault.store(
            name="test", cred_type=CredentialType.API_TOKEN,
            secret="old-token", tenant_id="org-a",
        )
        old_metadata = vault.get_metadata(cred_id)
        vault.update_secret(cred_id, "new-token")
        new_metadata = vault.get_metadata(cred_id)
        assert old_metadata["secret_hash_preview"] != new_metadata["secret_hash_preview"]

    def test_update_secret_returns_new_value_on_retrieve(self, vault):
        cred_id = vault.store(
            name="test", cred_type=CredentialType.SNMP_V2C,
            secret="old-secret", tenant_id="org-a",
        )
        vault.update_secret(cred_id, "new-secret")
        assert vault.retrieve(cred_id) == "new-secret"

    def test_update_nonexistent_returns_false(self, vault):
        assert vault.update_secret("nonexistent", "new") is False


class TestCredentialDeletion:
    def test_delete_credential(self, vault):
        cred_id = vault.store(
            name="to-delete", cred_type=CredentialType.SNMP_V2C,
            secret="secret", tenant_id="org-a",
        )
        assert vault.delete(cred_id) is True
        assert vault.get_metadata(cred_id) is None

    def test_delete_nonexistent_returns_false(self, vault):
        assert vault.delete("nonexistent") is False


class TestRotationManagement:
    def test_store_with_rotation_due(self, vault):
        cred_id = vault.store(
            name="test", cred_type=CredentialType.SNMP_V3,
            secret="secret", tenant_id="org-a",
            rotation_due_days=90,
        )
        metadata = vault.get_metadata(cred_id)
        assert metadata["rotation_due_at"] is not None

    def test_store_without_rotation_due(self, vault):
        cred_id = vault.store(
            name="test", cred_type=CredentialType.SNMP_V3,
            secret="secret", tenant_id="org-a",
            rotation_due_days=None,
        )
        metadata = vault.get_metadata(cred_id)
        assert metadata["rotation_due_at"] is None

    def test_check_rotation_due_returns_overdue(self, vault):
        """Credentials past their rotation due date should be flagged."""
        cred_id = vault.store(
            name="overdue", cred_type=CredentialType.API_TOKEN,
            secret="secret", tenant_id="org-a",
            rotation_due_days=0,  # due immediately (now)
        )
        # Manually set rotation_due_at to the past to ensure it's overdue
        vault._credentials[cred_id].rotation_due_at = time.time() - 1
        due = vault.check_rotation_due()
        assert len(due) >= 1
        assert due[0]["cred_id"] == cred_id


class TestIntegrityVerification:
    def test_verify_integrity_correct_plaintext(self, vault):
        cred_id = vault.store(
            name="test", cred_type=CredentialType.SNMP_V2C,
            secret="correct-secret", tenant_id="org-a",
        )
        assert vault.verify_integrity(cred_id, "correct-secret") is True

    def test_verify_integrity_wrong_plaintext(self, vault):
        cred_id = vault.store(
            name="test", cred_type=CredentialType.SNMP_V2C,
            secret="correct-secret", tenant_id="org-a",
        )
        assert vault.verify_integrity(cred_id, "wrong-secret") is False


class TestVaultStatus:
    def test_status_returns_dict(self, vault):
        vault.store(name="c1", cred_type=CredentialType.SNMP_V2C, secret="s1", tenant_id="org-a")
        status = vault.status()
        assert status["total_credentials"] == 1
        assert "snmp_v2c" in status["by_type"]
        assert status["by_type"]["snmp_v2c"] == 1

    def test_status_crypto_available(self):
        try:
            from cryptography.fernet import Fernet
            assert True  # cryptography is installed
        except ImportError:
            assert False, "cryptography should be installed"


class TestAuditCallback:
    def test_audit_callback_called_on_store(self):
        audit_log = []
        vault = CredentialVault(audit_callback=lambda **kwargs: audit_log.append(kwargs))
        vault.store(
            name="test", cred_type=CredentialType.SNMP_V2C,
            secret="secret", tenant_id="org-a", stored_by="admin",
        )
        assert len(audit_log) == 1
        assert audit_log[0]["action"] == "CREDENTIAL_STORE"
        assert audit_log[0]["actor"] == "admin"
        assert "secret" not in str(audit_log[0])  # secret never in audit log

    def test_audit_callback_called_on_retrieve(self):
        audit_log = []
        vault = CredentialVault(audit_callback=lambda **kwargs: audit_log.append(kwargs))
        cred_id = vault.store(
            name="test", cred_type=CredentialType.SNMP_V2C,
            secret="secret", tenant_id="org-a",
        )
        audit_log.clear()
        vault.retrieve(cred_id, retrieved_by="poller-1")
        assert len(audit_log) == 1
        assert audit_log[0]["action"] == "CREDENTIAL_RETRIEVE"
        assert audit_log[0]["actor"] == "poller-1"
