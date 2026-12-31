"""aiops.suppression.storm_suppressor — Alert storm suppression engine.

Uses Phase 2's topology graph to identify blast radius when a core device
fails, then suppresses all downstream alerts for the duration of the outage.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Callable

from ..correlation.engine import AlertEvent


# Sigma rules that should NEVER be suppressed (Critical-severity security alerts)
NEVER_SUPPRESS_RULES = {
    "WZ-S010",  # LSASS access (credential theft)
    "WZ-S013",  # SMB admin$ write (lateral movement)
    "WZ-S016",  # Ransomware file rename
    "WZ-S017",  # Inhibit system recovery
}


@dataclass
class SuppressionRule:
    """A suppression rule triggered by a device failure."""
    rule_id: str
    failed_device_id: str
    blast_radius: set[str]               # device_ids affected by the failure
    created_at: float = field(default_factory=time.time)
    expires_at: float = 0.0               # auto-expire after 30 min
    reason: str = ""

    def __post_init__(self) -> None:
        if self.expires_at == 0.0:
            self.expires_at = self.created_at + 1800  # 30 min default

    def is_expired(self, now: float | None = None) -> bool:
        now = now or time.time()
        return now > self.expires_at

    def is_active(self, now: float | None = None) -> bool:
        return not self.is_expired(now)

    def to_dict(self) -> dict:
        return {
            "rule_id": self.rule_id,
            "failed_device_id": self.failed_device_id,
            "blast_radius": list(self.blast_radius),
            "created_at": self.created_at,
            "expires_at": self.expires_at,
            "reason": self.reason,
            "is_active": self.is_active(),
        }


@dataclass
class SuppressedAlert:
    """An alert that was suppressed by a storm suppression rule."""
    alert_id: str
    rule_id: str
    device_id: str
    suppressed_by_rule: str              # the SuppressionRule.rule_id
    suppression_reason: str
    suppressed_at: float = field(default_factory=time.time)
    original_alert: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "alert_id": self.alert_id,
            "rule_id": self.rule_id,
            "device_id": self.device_id,
            "suppressed_by_rule": self.suppressed_by_rule,
            "suppression_reason": self.suppression_reason,
            "suppressed_at": self.suppressed_at,
        }


class AlertStormSuppressor:
    """Suppresses alert storms when core devices fail.

    Usage:
        suppressor = AlertStormSuppressor(
            topology_lookup=lambda device_id: set of blast_radius_device_ids,
            critical_chokepoints={"core-switch-01", "edge-router-01"},
        )
        # When a core device fails:
        suppressor.on_device_failure("core-switch-01")
        # Incoming alerts are checked:
        if suppressor.should_suppress(alert):
            # Don't page the SOC; log as suppressed
            suppressor.suppress(alert)
        else:
            # Normal alert flow
            page_soc(alert)
    """

    def __init__(
        self,
        topology_lookup: Callable[[str], set[str]] | None = None,
        critical_chokepoints: set[str] | None = None,
        suppression_timeout_s: int = 1800,    # 30 min
        never_suppress_rules: set[str] | None = None,
    ):
        self._topology_lookup = topology_lookup
        self._critical_chokepoints = critical_chokepoints or set()
        self._suppression_timeout = suppression_timeout_s
        self._never_suppress = never_suppress_rules or NEVER_SUPPRESS_RULES
        self._active_rules: dict[str, SuppressionRule] = {}  # rule_id → rule
        self._suppressed_alerts: list[SuppressedAlert] = []
        self._stats = {
            "rules_created": 0,
            "alerts_suppressed": 0,
            "alerts_passed": 0,
            "rules_expired": 0,
        }

    def set_critical_chokepoints(self, chokepoints: set[str]) -> None:
        """Update the set of critical chokepoint device IDs."""
        self._critical_chokepoints = chokepoints

    def on_device_failure(self, device_id: str, reason: str = "") -> SuppressionRule | None:
        """Called when a device fails. Creates a suppression rule if the device
        is a critical chokepoint and we have topology data.

        Returns the created SuppressionRule, or None if no suppression was created.
        """
        # Only suppress if the device is a known critical chokepoint
        if device_id not in self._critical_chokepoints:
            return None
        # Need topology to compute blast radius
        if not self._topology_lookup:
            return None
        try:
            blast = self._topology_lookup(device_id)
        except Exception:
            blast = set()
        if not blast:
            return None
        rule_id = f"suppress-{device_id}-{int(time.time())}"
        rule = SuppressionRule(
            rule_id=rule_id,
            failed_device_id=device_id,
            blast_radius=blast,
            reason=reason or f"Device {device_id} failure",
        )
        rule.expires_at = time.time() + self._suppression_timeout
        self._active_rules[rule_id] = rule
        self._stats["rules_created"] += 1
        return rule

    def on_device_recovery(self, device_id: str) -> list[SuppressionRule]:
        """Called when a device recovers. Removes all suppression rules
        for that device. Returns the removed rules."""
        removed = []
        to_remove = [
            rule for rule in self._active_rules.values()
            if rule.failed_device_id == device_id
        ]
        for rule in to_remove:
            del self._active_rules[rule.rule_id]
            self._stats["rules_expired"] += 1
            removed.append(rule)
        return removed

    def should_suppress(self, alert: AlertEvent) -> bool:
        """Check if an alert should be suppressed.

        Returns True if:
        - The alert's device is in an active suppression rule's blast radius
        - AND the alert's rule_id is NOT in the never_suppress list
        """
        # Never suppress Critical-severity security alerts
        if alert.rule_id in self._never_suppress:
            return False
        # Check all active suppression rules
        self._evict_expired()
        for rule in self._active_rules.values():
            if not rule.is_active():
                continue
            if alert.device_id in rule.blast_radius:
                return True
            # Also suppress alerts FROM the failed device itself (redundant)
            if alert.device_id == rule.failed_device_id:
                return True
        return False

    def suppress(self, alert: AlertEvent) -> SuppressedAlert:
        """Suppress an alert. Records it for later review."""
        # Find the matching rule
        matching_rule = None
        for rule in self._active_rules.values():
            if alert.device_id in rule.blast_radius or alert.device_id == rule.failed_device_id:
                matching_rule = rule
                break
        if matching_rule is None:
            # No matching rule — shouldn't be called if should_suppress returned False
            matching_rule = SuppressionRule(
                rule_id="unknown",
                failed_device_id="unknown",
                blast_radius=set(),
                reason="No matching rule",
            )
        suppressed = SuppressedAlert(
            alert_id=alert.alert_id,
            rule_id=alert.rule_id,
            device_id=alert.device_id,
            suppressed_by_rule=matching_rule.rule_id,
            suppression_reason=matching_rule.reason,
            original_alert=alert.to_dict(),
        )
        self._suppressed_alerts.append(suppressed)
        self._stats["alerts_suppressed"] += 1
        return suppressed

    def pass_through(self, alert: AlertEvent) -> None:
        """Record an alert that was NOT suppressed (for stats)."""
        self._stats["alerts_passed"] += 1

    def _evict_expired(self) -> None:
        """Remove expired suppression rules."""
        now = time.time()
        expired = [rule_id for rule_id, rule in self._active_rules.items() if rule.is_expired(now)]
        for rule_id in expired:
            del self._active_rules[rule_id]
            self._stats["rules_expired"] += 1

    def get_active_rules(self) -> list[SuppressionRule]:
        self._evict_expired()
        return list(self._active_rules.values())

    def get_suppressed_alerts(self, limit: int = 100) -> list[SuppressedAlert]:
        return self._suppressed_alerts[-limit:]

    def status(self) -> dict:
        self._evict_expired()
        return {
            "active_rules": len(self._active_rules),
            "critical_chokepoints": list(self._critical_chokepoints),
            "suppressed_alerts_count": len(self._suppressed_alerts),
            "never_suppress_rules": list(self._never_suppress),
            "stats": self._stats,
        }
