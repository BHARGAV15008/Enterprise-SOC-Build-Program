"""enterprise.audit.manager — Audit log manager with hash chaining.

Records admin actions (login, config change, report generation, etc.)
in a tamper-evident hash chain. Provides verification API to detect
any modification to historical entries.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .hasher import compute_hash, verify_chain, GENESIS_HASH


@dataclass
class AuditEntry:
    """A single audit log entry."""
    id: int | None = None
    timestamp: float = field(default_factory=time.time)
    actor: str = ""                    # username or service name
    action: str = ""                   # LOGIN | LOGOUT | CONFIG_CHANGE | etc.
    resource: str | None = None        # affected resource
    ip_address: str | None = None
    user_agent: str | None = None
    result: str = "success"            # success | failure | denied
    details: dict[str, Any] = field(default_factory=dict)
    prev_hash: str = GENESIS_HASH
    curr_hash: str = ""

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "timestamp": self.timestamp,
            "actor": self.actor,
            "action": self.action,
            "resource": self.resource,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "result": self.result,
            "details": self.details,
            "prev_hash": self.prev_hash,
            "curr_hash": self.curr_hash,
        }


@dataclass
class AuditChainVerification:
    """Result of verifying the audit chain integrity."""
    is_valid: bool
    entry_count: int
    first_broken_index: int | None = None
    broken_entry: dict | None = None
    verified_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "is_valid": self.is_valid,
            "entry_count": self.entry_count,
            "first_broken_index": self.first_broken_index,
            "verified_at": self.verified_at,
        }


class AuditLogManager:
    """Manages the hash-chained audit log.

    Usage:
        mgr = AuditLogManager(storage=storage)
        await mgr.start()
        await mgr.record(
            actor="admin@customer.internal",
            action="LOGIN",
            result="success",
            ip_address="10.0.0.5",
            details={"method": "saml"},
        )
        verification = await mgr.verify_chain()
        assert verification.is_valid is True
    """

    def __init__(self, storage: Any | None = None):
        self._storage = storage
        self._last_hash: str | None = None  # cached last hash for fast append
        self._entries: list[dict] = []      # in-memory buffer (for testing without DB)

    async def start(self) -> None:
        """Initialize — load the last hash from storage."""
        if self._storage:
            try:
                last = await self._storage.fetchrow(
                    "SELECT curr_hash FROM audit_log ORDER BY id DESC LIMIT 1"
                )
                if last:
                    self._last_hash = last["curr_hash"]
            except Exception:
                pass  # table might not exist yet

    async def record(
        self,
        actor: str,
        action: str,
        result: str = "success",
        resource: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditEntry:
        """Record a new audit entry. Returns the created AuditEntry."""
        details = details or {}
        prev_hash = self._last_hash or GENESIS_HASH
        curr_hash = compute_hash(prev_hash, actor, action, details)

        entry = AuditEntry(
            actor=actor,
            action=action,
            resource=resource,
            ip_address=ip_address,
            user_agent=user_agent,
            result=result,
            details=details,
            prev_hash=prev_hash,
            curr_hash=curr_hash,
        )

        # Persist to storage (or in-memory buffer)
        if self._storage:
            try:
                await self._storage.execute(
                    """INSERT INTO audit_log
                       (timestamp, actor, action, resource, ip_address, user_agent,
                        result, details, prev_hash, curr_hash)
                       VALUES (NOW(), $1, $2, $3, $4::inet, $5, $6, $7::jsonb, $8, $9)""",
                    actor, action, resource, ip_address, user_agent,
                    result, json.dumps(details, default=str), prev_hash, curr_hash,
                )
            except Exception:
                # Fall back to in-memory
                self._entries.append(entry.to_dict())
        else:
            self._entries.append(entry.to_dict())

        self._last_hash = curr_hash
        return entry

    async def query(
        self,
        actor: str | None = None,
        action: str | None = None,
        since: str | None = None,
        limit: int = 100,
    ) -> list[dict]:
        """Query the audit log with optional filters."""
        if self._storage:
            conditions = []
            params: list[Any] = []
            if actor:
                conditions.append(f"actor = ${len(params) + 1}")
                params.append(actor)
            if action:
                conditions.append(f"action = ${len(params) + 1}")
                params.append(action)
            if since:
                conditions.append(f"timestamp >= ${len(params) + 1}::timestamptz")
                params.append(since)
            where = " AND ".join(conditions) if conditions else "TRUE"
            params.append(limit)
            rows = await self._storage.fetch(
                f"SELECT * FROM audit_log WHERE {where} ORDER BY id DESC LIMIT ${len(params)}",
                *params
            )
            return [dict(r) for r in rows]
        else:
            # In-memory
            results = self._entries.copy()
            if actor:
                results = [e for e in results if e.get("actor") == actor]
            if action:
                results = [e for e in results if e.get("action") == action]
            return results[-limit:]

    async def verify_chain(self) -> AuditChainVerification:
        """Verify the integrity of the entire audit chain.

        Walks every entry from the first, recomputes each hash, and checks
        it matches the stored hash. Returns the first broken entry if any.
        """
        if self._storage:
            rows = await self._storage.fetch(
                "SELECT * FROM audit_log ORDER BY id ASC"
            )
            entries = [dict(r) for r in rows]
        else:
            entries = list(self._entries)

        if not entries:
            return AuditChainVerification(is_valid=True, entry_count=0)

        is_valid, broken_idx = verify_chain(entries)
        return AuditChainVerification(
            is_valid=is_valid,
            entry_count=len(entries),
            first_broken_index=broken_idx,
            broken_entry=entries[broken_idx] if broken_idx is not None else None,
        )

    async def get_entry_count(self) -> int:
        if self._storage:
            return await self._storage.fetchval("SELECT COUNT(*) FROM audit_log")
        return len(self._entries)

    def status(self) -> dict:
        return {
            "has_storage": self._storage is not None,
            "buffered_entries": len(self._entries),
            "last_hash_cached": self._last_hash is not None,
        }


# Need json import for the record method
import json
