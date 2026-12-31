"""discovery.snmp.client — SNMP session management.

Wraps PySNMP 7.x's v3arch asyncio API for clean usage.
Supports v1/v2c/v3.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# PySNMP 7.x v3arch asyncio API
from pysnmp.hlapi.v3arch.asyncio import (
    SnmpEngine, get_cmd as async_get_cmd,
    next_cmd as async_next_cmd,
    bulk_cmd as async_bulk_cmd,
)
from pysnmp.hlapi.v3arch import (
    CommunityData, UdpTransportTarget, ContextData,
    UsmUserData, ObjectType, ObjectIdentity,
)


class AuthError(Exception):
    """Raised when SNMP auth fails (wrong community, wrong v3 credentials)."""


@dataclass
class SNMPConfig:
    """SNMP session configuration."""
    host: str
    port: int = 161
    version: str = "2c"            # "1" | "2c" | "3"
    community: str = "public"      # for v1/v2c
    timeout: float = 5.0           # seconds
    retries: int = 2
    # v3-specific
    v3_user: str | None = None
    v3_auth_key: str | None = None
    v3_auth_protocol: str | None = "SHA"   # "MD5" | "SHA"
    v3_priv_key: str | None = None
    v3_priv_protocol: str | None = "AES"   # "DES" | "AES"
    v3_security_level: str = "authPriv"


@dataclass
class SNMPClient:
    """SNMP client wrapping PySNMP 7.x v3arch asyncio API.

    Usage:
        config = SNMPConfig(host="10.20.10.1", community="readonly")
        client = SNMPClient(config)
        # GET single OID
        value = await client.get(SYS_DESCR)
        # WALK subtree (uses GETBULK for v2c/v3)
        rows = await client.walk(LLDP_REM_CHASSIS_ID)
    """
    config: SNMPConfig
    _engine: SnmpEngine = field(default_factory=SnmpEngine)

    def _auth(self) -> Any:
        if self.config.version == "3":
            # Build UsmUserData with the right auth/priv protocols
            from pysnmp.hlapi.v3arch import usmHMACSHAAuthProtocol, usmAesCfb128Protocol, usmDESPrivProtocol, usmNoAuthProtocol, usmNoPrivProtocol
            auth_proto = usmHMACSHAAuthProtocol if self.config.v3_auth_protocol == "SHA" else None
            priv_proto = usmAesCfb128Protocol if self.config.v3_priv_protocol == "AES" else None
            return UsmUserData(
                userName=self.config.v3_user or "",
                authKey=self.config.v3_auth_key,
                privKey=self.config.v3_priv_key,
                authProtocol=auth_proto,
                privProtocol=priv_proto,
            )
        else:
            mp_model = 1 if self.config.version == "2c" else 0
            return CommunityData(self.config.community, mpModel=mp_model)

    def _transport(self) -> UdpTransportTarget:
        return UdpTransportTarget(
            (self.config.host, self.config.port),
            timeout=self.config.timeout,
            retries=self.config.retries,
        )

    async def get(self, oid: str) -> Any:
        """GET a single OID. Returns the value (str or int)."""
        iterator = await async_get_cmd(
            self._engine,
            self._auth(),
            self._transport(),
            ContextData(),
            ObjectType(ObjectIdentity(oid)),
        )
        error_indication, error_status, error_index, var_binds = iterator
        if error_indication:
            raise AuthError(f"SNMP GET error: {error_indication}")
        if error_status:
            raise AuthError(f"SNMP GET error: {error_status.prettyPrint()}")
        if not var_binds:
            return None
        return var_binds[0][1].prettyPrint()

    async def walk(self, oid: str, max_repetitions: int = 50) -> list[tuple[str, Any]]:
        """WALK a subtree using GETBULK (for v2c/v3) or GETNEXT (for v1).

        Returns a list of (oid, value) tuples.
        """
        if self.config.version == "1":
            return await self._walk_v1(oid)
        return await self._walk_bulk(oid, max_repetitions)

    async def _walk_bulk(self, oid: str, max_repetitions: int) -> list[tuple[str, Any]]:
        """Use GETBULK for v2c/v3 (much faster than GETNEXT)."""
        results: list[tuple[str, Any]] = []
        non_repeating = 0
        current_oid = oid
        for _ in range(1000):  # safety limit
            iterator = await async_bulk_cmd(
                self._engine,
                self._auth(),
                self._transport(),
                ContextData(),
                non_repeating,
                max_repetitions,
                ObjectType(ObjectIdentity(current_oid)),
            )
            error_indication, error_status, error_index, var_binds_table = iterator
            if error_indication:
                if "noSuchInstance" in str(error_indication) or "endOfMib" in str(error_indication):
                    break
                raise AuthError(f"SNMP BULK error: {error_indication}")
            if error_status:
                raise AuthError(f"SNMP BULK error: {error_status.prettyPrint()}")
            if not var_binds_table:
                break
            new_results = []
            for var_binds in var_binds_table:
                for var_bind in var_binds:
                    returned_oid = var_bind[0].prettyPrint()
                    returned_val = var_bind[1].prettyPrint()
                    # Check if we've left the subtree
                    if not returned_oid.startswith(oid + ".") and returned_oid != oid:
                        return results
                    new_results.append((returned_oid, returned_val))
                    current_oid = returned_oid
            if not new_results:
                break
            results.extend(new_results)
        return results

    async def _walk_v1(self, oid: str) -> list[tuple[str, Any]]:
        """Fallback: GETNEXT walk for v1 (slow)."""
        results: list[tuple[str, Any]] = []
        current_oid = oid
        for _ in range(1000):  # safety limit
            iterator = await async_next_cmd(
                self._engine,
                self._auth(),
                self._transport(),
                ContextData(),
                ObjectType(ObjectIdentity(current_oid)),
            )
            error_indication, error_status, error_index, var_binds_table = iterator
            if error_indication or error_status or not var_binds_table:
                break
            for var_binds in var_binds_table:
                for var_bind in var_binds:
                    returned_oid = var_bind[0].prettyPrint()
                    returned_val = var_bind[1].prettyPrint()
                    if not returned_oid.startswith(oid + "."):
                        return results
                    results.append((returned_oid, returned_val))
                    current_oid = returned_oid
        return results
