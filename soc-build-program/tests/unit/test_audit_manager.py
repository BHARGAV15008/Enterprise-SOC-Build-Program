"""tests.unit.test_audit_manager — Hash-chained audit log tests."""
from __future__ import annotations

import pytest
import pytest_asyncio

from enterprise.audit.manager import AuditLogManager, AuditEntry, AuditChainVerification
from enterprise.audit.hasher import compute_hash, verify_chain, GENESIS_HASH


class TestHasher:
    def test_compute_hash_is_deterministic(self):
        h1 = compute_hash("prev", "user1", "LOGIN", {"ip": "10.0.0.1"})
        h2 = compute_hash("prev", "user1", "LOGIN", {"ip": "10.0.0.1"})
        assert h1 == h2

    def test_compute_hash_changes_with_different_input(self):
        h1 = compute_hash("prev", "user1", "LOGIN", {"ip": "10.0.0.1"})
        h2 = compute_hash("prev", "user2", "LOGIN", {"ip": "10.0.0.1"})
        assert h1 != h2

    def test_compute_hash_changes_with_different_details(self):
        h1 = compute_hash("prev", "user1", "LOGIN", {"ip": "10.0.0.1"})
        h2 = compute_hash("prev", "user1", "LOGIN", {"ip": "10.0.0.2"})
        assert h1 != h2

    def test_verify_chain_valid(self):
        entries = [
            {"actor": "user1", "action": "LOGIN", "details": {"ip": "1"}},
            {"actor": "user2", "action": "LOGOUT", "details": {"ip": "2"}},
        ]
        # Build the chain
        prev = GENESIS_HASH
        for e in entries:
            e["curr_hash"] = compute_hash(prev, e["actor"], e["action"], e["details"])
            prev = e["curr_hash"]
        is_valid, broken_idx = verify_chain(entries)
        assert is_valid is True
        assert broken_idx is None

    def test_verify_chain_detects_tampering(self):
        entries = [
            {"actor": "user1", "action": "LOGIN", "details": {"ip": "1"}},
            {"actor": "user2", "action": "LOGOUT", "details": {"ip": "2"}},
        ]
        prev = GENESIS_HASH
        for e in entries:
            e["curr_hash"] = compute_hash(prev, e["actor"], e["action"], e["details"])
            prev = e["curr_hash"]
        # Tamper with the first entry's details
        entries[0]["details"] = {"ip": "999"}
        is_valid, broken_idx = verify_chain(entries)
        assert is_valid is False
        assert broken_idx == 0  # first entry is broken

    def test_verify_empty_chain(self):
        is_valid, broken_idx = verify_chain([])
        assert is_valid is True
        assert broken_idx is None


@pytest_asyncio.fixture
async def audit_manager():
    mgr = AuditLogManager(storage=None)  # in-memory mode
    await mgr.start()
    return mgr


class TestAuditLogManager:
    @pytest.mark.asyncio
    async def test_record_returns_entry(self, audit_manager):
        entry = await audit_manager.record(
            actor="admin",
            action="LOGIN",
            result="success",
            details={"method": "saml"},
        )
        assert isinstance(entry, AuditEntry)
        assert entry.actor == "admin"
        assert entry.action == "LOGIN"
        assert entry.curr_hash != ""
        assert entry.prev_hash == GENESIS_HASH  # first entry

    @pytest.mark.asyncio
    async def test_chain_links_entries(self, audit_manager):
        """Each entry's prev_hash should equal the previous entry's curr_hash."""
        e1 = await audit_manager.record(actor="user1", action="LOGIN")
        e2 = await audit_manager.record(actor="user2", action="LOGOUT")
        assert e2.prev_hash == e1.curr_hash

    @pytest.mark.asyncio
    async def test_verify_chain_valid(self, audit_manager):
        await audit_manager.record(actor="user1", action="LOGIN")
        await audit_manager.record(actor="user2", action="CONFIG_CHANGE")
        await audit_manager.record(actor="user3", action="REPORT_GENERATE")
        verification = await audit_manager.verify_chain()
        assert isinstance(verification, AuditChainVerification)
        assert verification.is_valid is True
        assert verification.entry_count == 3
        assert verification.first_broken_index is None

    @pytest.mark.asyncio
    async def test_verify_chain_detects_tampering(self, audit_manager):
        await audit_manager.record(actor="user1", action="LOGIN")
        await audit_manager.record(actor="user2", action="CONFIG_CHANGE")
        # Tamper with the first entry
        audit_manager._entries[0]["details"] = {"tampered": True}
        verification = await audit_manager.verify_chain()
        assert verification.is_valid is False
        assert verification.first_broken_index == 0

    @pytest.mark.asyncio
    async def test_query_by_actor(self, audit_manager):
        await audit_manager.record(actor="admin", action="LOGIN")
        await audit_manager.record(actor="user1", action="LOGIN")
        await audit_manager.record(actor="admin", action="CONFIG_CHANGE")
        entries = await audit_manager.query(actor="admin")
        assert len(entries) == 2
        assert all(e["actor"] == "admin" for e in entries)

    @pytest.mark.asyncio
    async def test_query_by_action(self, audit_manager):
        await audit_manager.record(actor="admin", action="LOGIN")
        await audit_manager.record(actor="user1", action="LOGOUT")
        await audit_manager.record(actor="admin", action="LOGIN")
        entries = await audit_manager.query(action="LOGIN")
        assert len(entries) == 2
        assert all(e["action"] == "LOGIN" for e in entries)

    @pytest.mark.asyncio
    async def test_get_entry_count(self, audit_manager):
        await audit_manager.record(actor="a", action="x")
        await audit_manager.record(actor="b", action="y")
        count = await audit_manager.get_entry_count()
        assert count == 2

    def test_status(self, audit_manager):
        status = audit_manager.status()
        assert "has_storage" in status
        assert status["has_storage"] is False  # in-memory mode
