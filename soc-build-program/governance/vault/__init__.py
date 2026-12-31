"""governance.vault — Encrypted credential store for sensitive device secrets.

Uses Fernet (AES-256-CBC + HMAC-SHA256) to encrypt credentials at rest.
Secrets are NEVER returned in API responses — only metadata (name, type,
created_at, last_used). The actual secret value is only accessed via
`retrieve_secret()` which is called internally by the SNMP poller, SSH
client, or API client — never exposed to the UI.
"""
from .vault import CredentialVault, StoredCredential, CredentialType

__all__ = ["CredentialVault", "StoredCredential", "CredentialType"]
