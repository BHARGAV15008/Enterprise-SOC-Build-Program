"""enterprise.audit.hasher — SHA-256 hash chain utilities.

Each audit entry's hash = SHA256(prev_hash | actor | action | canonical_json(details)).
This makes tampering detectable: changing any entry breaks all subsequent hashes.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

GENESIS_HASH = "GENESIS"


def compute_hash(
    prev_hash: str,
    actor: str,
    action: str,
    details: dict[str, Any],
) -> str:
    """Compute the SHA-256 hash for an audit entry.

    The hash chains: prev_hash + actor + action + canonical JSON of details.
    Canonical JSON (sorted keys, no whitespace) ensures deterministic hashing.
    """
    canonical = json.dumps(details, sort_keys=True, separators=(",", ":"))
    raw = f"{prev_hash}|{actor}|{action}|{canonical}"
    return hashlib.sha256(raw.encode()).hexdigest()


def verify_chain(entries: list[dict]) -> tuple[bool, int | None]:
    """Verify the integrity of a hash chain.

    Returns (is_valid, first_broken_index).
    If is_valid is True, first_broken_index is None.
    If is_valid is False, first_broken_index is the index of the first tampered entry.
    """
    prev_hash = GENESIS_HASH
    for i, entry in enumerate(entries):
        expected_hash = compute_hash(
            prev_hash=prev_hash,
            actor=entry.get("actor", ""),
            action=entry.get("action", ""),
            details=entry.get("details", {}),
        )
        if entry.get("curr_hash") != expected_hash:
            return False, i
        prev_hash = entry["curr_hash"]
    return True, None
