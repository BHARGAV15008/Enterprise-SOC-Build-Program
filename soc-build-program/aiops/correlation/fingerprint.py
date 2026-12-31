"""aiops.correlation.fingerprint — Alert fingerprinting for deduplication.

Fingerprint = SHA256(rule_id + device_id + MITRE_technique + metric_hash)
Where metric_hash = hash of the metric value rounded to nearest 10%.

Two alerts with the same fingerprint within 5 minutes are considered duplicates.
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass


@dataclass
class Fingerprint:
    """An alert fingerprint."""
    hash: str
    rule_id: str
    device_id: str
    mitre_technique: str
    metric_hash: str | None
    created_at: float

    def to_dict(self) -> dict:
        return {
            "hash": self.hash,
            "rule_id": self.rule_id,
            "device_id": self.device_id,
            "mitre_technique": self.mitre_technique,
            "metric_hash": self.metric_hash,
            "created_at": self.created_at,
        }


class AlertFingerprinter:
    """Generates fingerprints for alerts to enable deduplication.

    Usage:
        fp = AlertFingerprinter()
        fingerprint = fp.fingerprint(
            rule_id="WZ-S010",
            device_id="sw1",
            mitre_technique="T1003.001",
            metric_value=42.5,
        )
        # Two alerts with the same fingerprint within 5 min are duplicates.
    """

    def __init__(self, metric_bucket_pct: float = 0.1):
        """metric_bucket_pct: round metric values to this percentage (default 10%).
        So 42.5 and 44.2 both map to the same bucket (40-50%).
        """
        self.metric_bucket_pct = metric_bucket_pct

    def fingerprint(
        self,
        rule_id: str,
        device_id: str,
        mitre_technique: str = "",
        metric_value: float | None = None,
    ) -> Fingerprint:
        """Generate a fingerprint for an alert.

        If metric_value is provided, it's bucketed to reduce cardinality
        (so similar values dedup together). If None, only rule+device+MITRE
        are used.
        """
        metric_hash = None
        if metric_value is not None:
            bucket = round(metric_value / (1.0 / self.metric_bucket_pct)) * (1.0 / self.metric_bucket_pct)
            metric_hash = f"{bucket:.1f}"

        raw = f"{rule_id}|{device_id}|{mitre_technique}|{metric_hash or ''}"
        hash_val = hashlib.sha256(raw.encode()).hexdigest()[:16]
        return Fingerprint(
            hash=hash_val,
            rule_id=rule_id,
            device_id=device_id,
            mitre_technique=mitre_technique,
            metric_hash=metric_hash,
            created_at=time.time(),
        )

    def is_duplicate(
        self, fp1: Fingerprint, fp2: Fingerprint, window_seconds: int = 300
    ) -> bool:
        """Check if two fingerprints are duplicates (same hash + within time window)."""
        if fp1.hash != fp2.hash:
            return False
        return abs(fp1.created_at - fp2.created_at) <= window_seconds

    def is_related(
        self, fp1: Fingerprint, fp2: Fingerprint, window_seconds: int = 300
    ) -> bool:
        """Check if two fingerprints are related (same rule+device, different metric)."""
        if fp1.rule_id != fp2.rule_id:
            return False
        if fp1.device_id != fp2.device_id:
            return False
        if fp1.metric_hash == fp2.metric_hash:
            return False  # same hash = duplicate, not related
        return abs(fp1.created_at - fp2.created_at) <= window_seconds

    def is_tactic_cluster(
        self, fp1: Fingerprint, fp2: Fingerprint, window_seconds: int = 300
    ) -> bool:
        """Check if two fingerprints are in the same MITRE tactic cluster.
        (Different rule_id + same device + same MITRE tactic prefix.)
        """
        if fp1.rule_id == fp2.rule_id:
            return False  # same rule = handled by is_duplicate or is_related
        if fp1.device_id != fp2.device_id:
            return False
        if not fp1.mitre_technique or not fp2.mitre_technique:
            return False
        # Same tactic = same MITRE technique prefix (e.g., T1003.001 and T1003.002 → T1003)
        tactic1 = fp1.mitre_technique.split(".")[0]
        tactic2 = fp2.mitre_technique.split(".")[0]
        if tactic1 != tactic2:
            return False
        return abs(fp1.created_at - fp2.created_at) <= window_seconds
