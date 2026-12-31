"""
ingestion/gateway/auth.py — JWT token authentication for the ingestion gateway.

Probes authenticate by calling /v1/probe/register with their one-time enrollment
token. The gateway returns a signed JWT (1h TTL). Subsequent requests present the
JWT in the Authorization: Bearer header.

The JWT contains:
  - sub: probe_id (e.g., "probe-hq-datacenter")
  - site_id: the site this probe belongs to (e.g., "hq-datacenter")
  - iat: issued-at timestamp
  - exp: expiry timestamp (iat + 1h)
  - scope: ["ingest:metrics", "ingest:flows", "ingest:syslog"]

Tokens are signed with HS256. The signing key rotates weekly (same cadence as
the Wazuh Authorization Secret — see wazuh/cluster/secret-rotation.md).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass, field
from typing import Any

# In production, this would come from Ansible Vault / a KMS-backed secret
DEFAULT_SIGNING_KEY = "soc-internal-signing-key-rotate-weekly-via-ansible-vault"
DEFAULT_TOKEN_TTL = 3600  # 1 hour


@dataclass
class TokenClaims:
    sub: str                 # probe_id
    site_id: str
    iat: int
    exp: int
    scope: list[str]


class JWTAuthError(Exception):
    pass


def _b64url_encode(data: bytes) -> str:
    import base64
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _b64url_decode(s: str) -> bytes:
    import base64
    padding = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + padding)


def issue_token(
    probe_id: str,
    site_id: str,
    signing_key: str = DEFAULT_SIGNING_KEY,
    ttl: int = DEFAULT_TOKEN_TTL,
    scope: list[str] | None = None,
) -> str:
    """Issue a signed JWT for a registered probe."""
    if scope is None:
        scope = ["ingest:metrics", "ingest:flows", "ingest:syslog"]
    header = {"alg": "HS256", "typ": "JWT"}
    now = int(time.time())
    payload = {
        "sub": probe_id,
        "site_id": site_id,
        "iat": now,
        "exp": now + ttl,
        "scope": scope,
    }
    h = _b64url_encode(json.dumps(header, separators=(",", ":")).encode())
    p = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode())
    signing_input = f"{h}.{p}".encode()
    sig = hmac.new(signing_key.encode(), signing_input, hashlib.sha256).digest()
    s = _b64url_encode(sig)
    return f"{h}.{p}.{s}"


def verify_token(
    token: str, signing_key: str = DEFAULT_SIGNING_KEY
) -> TokenClaims:
    """Verify a JWT signature and expiry. Returns claims or raises JWTAuthError."""
    try:
        parts = token.split(".")
        if len(parts) != 3:
            raise JWTAuthError("Malformed token: expected 3 parts")
        h, p, s = parts
        signing_input = f"{h}.{p}".encode()
        expected_sig = hmac.new(signing_key.encode(), signing_input, hashlib.sha256).digest()
        actual_sig = _b64url_decode(s)
        if not hmac.compare_digest(expected_sig, actual_sig):
            raise JWTAuthError("Invalid signature")
        payload = json.loads(_b64url_decode(p))
        now = int(time.time())
        if now >= payload.get("exp", 0):
            raise JWTAuthError("Token expired")
        return TokenClaims(
            sub=payload["sub"],
            site_id=payload["site_id"],
            iat=payload["iat"],
            exp=payload["exp"],
            scope=payload.get("scope", []),
        )
    except (KeyError, ValueError) as e:
        raise JWTAuthError(f"Malformed token payload: {e}")


def check_scope(claims: TokenClaims, required_scope: str) -> None:
    """Raise JWTAuthError if the claims don't include the required scope."""
    if required_scope not in claims.scope:
        raise JWTAuthError(
            f"Token for probe '{claims.sub}' lacks required scope '{required_scope}'"
        )
