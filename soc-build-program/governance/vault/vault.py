"""governance.vault.vault — Encrypted credential store using Fernet (AES-256).

CRITICAL SECURITY RULES:
  1. Secrets are encrypted at rest with Fernet (AES-256-CBC + HMAC-SHA256)
  2. Secrets are NEVER returned in API responses — only metadata
  3. Secrets are NEVER logged — log only the credential name + type
  4. The master key is loaded from environment (never hardcoded)
  5. Access to secrets is audit-logged (who retrieved what, when)

Usage:
    vault = CredentialVault(master_key=os.environ["VAULT_MASTER_KEY"])
    cred_id = vault.store(
        name="core-switch-snmp",
        cred_type=CredentialType.SNMP_V2C,
        secret="readonly-community-string",
        tenant_id="org-HSb",
        stored_by="admin@customer.internal",
    )
    # Later, the SNMP poller retrieves the secret:
    secret = vault.retrieve(cred_id, retrieved_by="poller-worker-1")
    # API response (metadata only — no secret value):
    metadata = vault.get_metadata(cred_id)
"""
from __future__ import annotations

import hashlib
import time
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

try:
    from cryptography.fernet import Fernet
    HAS_CRYPTO = True
except ImportError:
    HAS_CRYPTO = False


class CredentialType(str, Enum):
    SNMP_V2C = "snmp_v2c"              # SNMP v2c community string
    SNMP_V3 = "snmp_v3"                # SNMP v3 credentials (auth + priv keys)
    SSH_KEY = "ssh_key"                # SSH private key
    SSH_PASSWORD = "ssh_password"      # SSH password
    API_TOKEN = "api_token"            # API bearer token
    WEBHOOK_SECRET = "webhook_secret"  # Webhook signing secret
    DATABASE_PASSWORD = "db_password" # Database connection password
    CUSTOM = "custom"                  # Custom secret type


@dataclass
class StoredCredential:
    """Metadata for a stored credential (secret value is NOT included)."""
    cred_id: str
    name: str                          # human-readable name
    cred_type: CredentialType
    tenant_id: str                     # tenant this credential belongs to
    description: str = ""
    encrypted_secret: bytes = b""      # encrypted blob (never returned in API responses)
    secret_hash: str = ""             # SHA-256 hash of the plaintext (for change detection)
    created_by: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)
    last_used_at: float | None = None
    last_used_by: str | None = None
    rotation_due_at: float | None = None  # timestamp when rotation is due
    access_count: int = 0

    def to_metadata_dict(self) -> dict:
        """Return metadata ONLY — never the encrypted secret or plaintext.

        This is what API responses return. The secret value is never exposed.
        """
        return {
            "cred_id": self.cred_id,
            "name": self.name,
            "cred_type": self.cred_type.value,
            "tenant_id": self.tenant_id,
            "description": self.description,
            "created_by": self.created_by,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "last_used_at": self.last_used_at,
            "last_used_by": self.last_used_by,
            "rotation_due_at": self.rotation_due_at,
            "access_count": self.access_count,
            "secret_hash_preview": self.secret_hash[:8] + "..." if self.secret_hash else None,
        }


class CredentialVault:
    """Encrypted credential store.

    CRITICAL: The retrieve() method returns the PLAINTEXT secret. This method
    should ONLY be called by internal services (SNMP poller, SSH client, API
    client) — NEVER from an API endpoint that returns data to the UI.

    All access is audit-logged via the provided audit callback.
    """

    def __init__(self, master_key: str | None = None, audit_callback=None):
        """Initialize the vault with a master encryption key.

        The master key should be a Fernet key (44 chars, base64-encoded).
        If not provided, generates a new one (for testing only — in production
        the key MUST come from environment or KMS).
        """
        self._audit = audit_callback
        self._credentials: dict[str, StoredCredential] = {}

        if not HAS_CRYPTO:
            # Fallback: no encryption (DEVELOPMENT ONLY — never use in production)
            self._fernet = None
            self._master_key_raw = master_key or "insecure-dev-key"
        else:
            if master_key:
                # Validate the key format
                try:
                    self._fernet = Fernet(master_key.encode() if isinstance(master_key, str) else master_key)
                except Exception:
                    # Invalid key format — generate a new one
                    self._fernet = Fernet(Fernet.generate_key())
            else:
                # Generate a new key (testing only)
                self._fernet = Fernet(Fernet.generate_key())

    def store(
        self,
        name: str,
        cred_type: CredentialType,
        secret: str,
        tenant_id: str,
        stored_by: str = "system",
        description: str = "",
        rotation_due_days: int | None = 90,
    ) -> str:
        """Store a new credential. Returns the cred_id.

        The secret is encrypted with Fernet (AES-256) before storage.
        A SHA-256 hash of the plaintext is stored for change detection
        (the hash is NOT reversible — it's only used to detect if the
        secret was changed without updating the vault).
        """
        cred_id = f"cred-{uuid.uuid4().hex[:12]}"

        # Encrypt the secret
        if self._fernet:
            encrypted = self._fernet.encrypt(secret.encode())
        else:
            # Fallback (dev only): "encrypt" with simple XOR (NOT secure)
            encrypted = self._xor_dev(secret)

        # Hash the plaintext for change detection
        secret_hash = hashlib.sha256(secret.encode()).hexdigest()

        # Compute rotation due timestamp
        rotation_due = None
        if rotation_due_days:
            rotation_due = time.time() + (rotation_due_days * 86400)

        cred = StoredCredential(
            cred_id=cred_id,
            name=name,
            cred_type=cred_type,
            tenant_id=tenant_id,
            description=description,
            encrypted_secret=encrypted,
            secret_hash=secret_hash,
            created_by=stored_by,
            rotation_due_at=rotation_due,
        )
        self._credentials[cred_id] = cred

        # Audit log (never log the secret itself)
        if self._audit:
            self._audit(
                actor=stored_by,
                action="CREDENTIAL_STORE",
                resource=cred_id,
                details={"name": name, "type": cred_type.value, "tenant_id": tenant_id},
            )

        return cred_id

    def retrieve(self, cred_id: str, retrieved_by: str = "system") -> str | None:
        """Retrieve the PLAINTEXT secret.

        CRITICAL: This method returns the actual secret value. It should
        ONLY be called by internal services — NEVER from an API endpoint
        that returns data to the UI.

        All access is audit-logged.
        """
        cred = self._credentials.get(cred_id)
        if cred is None:
            return None

        # Decrypt
        if self._fernet:
            try:
                plaintext = self._fernet.decrypt(cred.encrypted_secret).decode()
            except Exception:
                return None
        else:
            plaintext = self._xor_dev(cred.encrypted_secret.encode() if isinstance(cred.encrypted_secret, str) else cred.encrypted_secret)

        # Update access metadata
        cred.last_used_at = time.time()
        cred.last_used_by = retrieved_by
        cred.access_count += 1

        # Audit log (never log the secret itself)
        if self._audit:
            self._audit(
                actor=retrieved_by,
                action="CREDENTIAL_RETRIEVE",
                resource=cred_id,
                details={"name": cred.name, "type": cred.cred_type.value},
            )

        return plaintext

    def get_metadata(self, cred_id: str) -> dict | None:
        """Get credential metadata (NO secret value). For API responses."""
        cred = self._credentials.get(cred_id)
        if cred is None:
            return None
        return cred.to_metadata_dict()

    def list_credentials(
        self, tenant_id: str | None = None, cred_type: CredentialType | None = None
    ) -> list[dict]:
        """List credential metadata (NO secret values). For API responses."""
        result = []
        for cred in self._credentials.values():
            if tenant_id and cred.tenant_id != tenant_id:
                continue
            if cred_type and cred.cred_type != cred_type:
                continue
            result.append(cred.to_metadata_dict())
        return result

    def update_secret(
        self, cred_id: str, new_secret: str, updated_by: str = "system"
    ) -> bool:
        """Update the secret value for an existing credential."""
        cred = self._credentials.get(cred_id)
        if cred is None:
            return False

        # Re-encrypt
        if self._fernet:
            cred.encrypted_secret = self._fernet.encrypt(new_secret.encode())
        else:
            cred.encrypted_secret = self._xor_dev(new_secret)

        cred.secret_hash = hashlib.sha256(new_secret.encode()).hexdigest()
        cred.updated_at = time.time()

        if self._audit:
            self._audit(
                actor=updated_by,
                action="CREDENTIAL_UPDATE",
                resource=cred_id,
                details={"name": cred.name, "type": cred.cred_type.value},
            )

        return True

    def delete(self, cred_id: str, deleted_by: str = "system") -> bool:
        """Delete a credential (irreversible)."""
        cred = self._credentials.get(cred_id)
        if cred is None:
            return False

        if self._audit:
            self._audit(
                actor=deleted_by,
                action="CREDENTIAL_DELETE",
                resource=cred_id,
                details={"name": cred.name, "type": cred.cred_type.value},
            )

        del self._credentials[cred_id]
        return True

    def check_rotation_due(self) -> list[dict]:
        """Check which credentials are due for rotation."""
        now = time.time()
        due = []
        for cred in self._credentials.values():
            if cred.rotation_due_at and cred.rotation_due_at <= now:
                due.append(cred.to_metadata_dict())
        return due

    def verify_integrity(self, cred_id: str, plaintext: str) -> bool:
        """Verify that a plaintext matches the stored hash (change detection)."""
        cred = self._credentials.get(cred_id)
        if cred is None:
            return False
        expected_hash = hashlib.sha256(plaintext.encode()).hexdigest()
        return expected_hash == cred.secret_hash

    def _xor_dev(self, data: str | bytes) -> bytes:
        """DEV-ONLY fallback encryption (NOT secure — for testing without cryptography)."""
        if isinstance(data, str):
            data = data.encode()
        key = self._master_key_raw.encode() if hasattr(self, '_master_key_raw') else b"insecure-dev-key"
        return bytes(b ^ key[i % len(key)] for i, b in enumerate(data))

    def status(self) -> dict:
        return {
            "crypto_available": HAS_CRYPTO,
            "total_credentials": len(self._credentials),
            "by_type": {
                t.value: sum(1 for c in self._credentials.values() if c.cred_type == t)
                for t in CredentialType
            },
            "rotation_due": len(self.check_rotation_due()),
        }
