"""aiops.dedup.deduplicator — Cross-rule-family alert deduplication.

Uses the AlertFingerprinter to detect:
  - Exact duplicates (same fingerprint within 5 min) → suppress
  - Related alerts (same rule+device, different metric) → group
  - Tactic clusters (different rule, same MITRE tactic) → group

Target: 70%+ alert volume reduction in steady state.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from ..correlation.fingerprint import AlertFingerprinter, Fingerprint
from ..correlation.engine import AlertEvent


class DedupAction(str, Enum):
    PASS = "PASS"                      # alert is new, pass through
    SUPPRESS_DUPLICATE = "SUPPRESS_DUPLICATE"  # exact duplicate, suppress
    GROUP_RELATED = "GROUP_RELATED"     # same rule+device, different metric → group
    GROUP_TACTIC = "GROUP_TACTIC"       # same tactic across rules → cluster


@dataclass
class DedupResult:
    """Result of deduplication check."""
    action: DedupAction
    alert: AlertEvent
    matched_fingerprint: Fingerprint | None = None
    group_key: str | None = None
    dedup_count: int = 1                # how many alerts this one represents
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "action": self.action.value,
            "alert_id": self.alert.alert_id,
            "group_key": self.group_key,
            "dedup_count": self.dedup_count,
            "reason": self.reason,
        }


class AlertDeduplicator:
    """Cross-rule-family alert deduplicator.

    Usage:
        deduper = AlertDeduplicator()
        result = deduper.check(alert)
        if result.action == DedupAction.SUPPRESS_DUPLICATE:
            # Don't page the SOC — this is a duplicate
            log_suppressed(alert)
        elif result.action == DedupAction.GROUP_RELATED:
            # Add to an existing alert group
            add_to_group(result.group_key, alert)
        else:
            # New alert — pass through
            page_soc(alert)
    """

    def __init__(
        self,
        fingerprinter: AlertFingerprinter | None = None,
        window_seconds: int = 300,       # 5 min dedup window
        max_group_size: int = 100,       # cap dedup count per fingerprint
    ):
        self._fingerprinter = fingerprinter or AlertFingerprinter()
        self._window = window_seconds
        self._max_group_size = max_group_size
        # Track fingerprints seen in the current window
        self._seen: dict[str, Fingerprint] = {}  # hash → fingerprint
        self._counts: dict[str, int] = {}         # hash → count
        self._groups: dict[str, list[str]] = {}   # group_key → [alert_ids]

    def _evict_old(self) -> None:
        """Remove fingerprints older than the dedup window.

        Uses the current wall-clock time to determine age, since fingerprints
        are stored with their creation time. Alerts with old timestamps should
        not trigger dedup because their fingerprints will have been evicted.
        """
        now = time.time()
        to_remove = [
            h for h, fp in self._seen.items()
            if now - fp.created_at > self._window
        ]
        for h in to_remove:
            del self._seen[h]
            self._counts.pop(h, None)

    def check(self, alert: AlertEvent) -> DedupResult:
        """Check if an alert should be deduplicated.

        Returns a DedupResult with the recommended action.
        """
        # Evict old fingerprints first
        self._evict_old()

        # Compute fingerprint — use the alert's timestamp for the fingerprint
        fp = self._fingerprinter.fingerprint(
            rule_id=alert.rule_id,
            device_id=alert.device_id,
            mitre_technique=alert.mitre_technique,
            metric_value=alert.metric_value,
        )
        # Override the fingerprint's created_at with the alert's timestamp
        # so that old alerts don't match against new fingerprints
        fp.created_at = alert.timestamp

        # Check for exact duplicate
        if fp.hash in self._seen:
            existing = self._seen[fp.hash]
            if self._fingerprinter.is_duplicate(existing, fp, self._window):
                self._counts[fp.hash] = min(self._counts.get(fp.hash, 1) + 1, self._max_group_size)
                return DedupResult(
                    action=DedupAction.SUPPRESS_DUPLICATE,
                    alert=alert,
                    matched_fingerprint=existing,
                    dedup_count=self._counts[fp.hash],
                    reason=f"Exact duplicate of alert (fingerprint {fp.hash}), count={self._counts[fp.hash]}",
                )

        # Check for related (same rule + device, different metric)
        for existing_hash, existing_fp in self._seen.items():
            if existing_fp.rule_id != alert.rule_id:
                continue
            if existing_fp.device_id != alert.device_id:
                continue
            if existing_fp.metric_hash == fp.metric_hash:
                continue  # same hash = handled above
            if self._fingerprinter.is_related(existing_fp, fp, self._window):
                group_key = f"related:{alert.rule_id}:{alert.device_id}"
                self._groups.setdefault(group_key, []).append(alert.alert_id)
                return DedupResult(
                    action=DedupAction.GROUP_RELATED,
                    alert=alert,
                    matched_fingerprint=existing_fp,
                    group_key=group_key,
                    reason=f"Related to alert (same rule {alert.rule_id} on device {alert.device_id})",
                )

        # Check for tactic cluster (different rule, same MITRE tactic)
        for existing_hash, existing_fp in self._seen.items():
            if existing_fp.rule_id == alert.rule_id:
                continue  # same rule = handled above
            if existing_fp.device_id != alert.device_id:
                continue
            if self._fingerprinter.is_tactic_cluster(existing_fp, fp, self._window):
                tactic = fp.mitre_technique.split(".")[0] if fp.mitre_technique else "unknown"
                group_key = f"tactic:{tactic}:{alert.device_id}"
                self._groups.setdefault(group_key, []).append(alert.alert_id)
                return DedupResult(
                    action=DedupAction.GROUP_TACTIC,
                    alert=alert,
                    matched_fingerprint=existing_fp,
                    group_key=group_key,
                    reason=f"Tactic cluster: MITRE {tactic} on device {alert.device_id}",
                )

        # New alert — pass through
        self._seen[fp.hash] = fp
        self._counts[fp.hash] = 1
        return DedupResult(
            action=DedupAction.PASS,
            alert=alert,
            reason="New alert (no duplicates found)",
        )

    def get_group(self, group_key: str) -> list[str]:
        """Get all alert IDs in a group."""
        return self._groups.get(group_key, [])

    def get_reduction_stats(self) -> dict:
        """Return dedup effectiveness stats."""
        total_alerts = sum(self._counts.values())
        unique_alerts = len(self._seen)
        if total_alerts == 0:
            reduction_pct = 0.0
        else:
            reduction_pct = ((total_alerts - unique_alerts) / total_alerts) * 100
        return {
            "total_alerts_seen": total_alerts,
            "unique_fingerprints": unique_alerts,
            "suppressed_count": total_alerts - unique_alerts,
            "reduction_pct": round(reduction_pct, 1),
            "active_groups": len(self._groups),
            "group_details": {
                k: len(v) for k, v in self._groups.items()
            },
        }

    def status(self) -> dict:
        return {
            "window_seconds": self._window,
            "tracked_fingerprints": len(self._seen),
            "active_groups": len(self._groups),
            "reduction_stats": self.get_reduction_stats(),
        }
