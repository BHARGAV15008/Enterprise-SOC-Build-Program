"""
tests/unit/test_mock_alert_generator.py

Unit tests for the mock-alert-generator.py script. Does NOT require an
Elasticsearch instance — just verifies the alert templates are well-formed.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path("/home/z/my-project/download/soc-build-program")
MAG_PATH = ROOT / "scripts" / "python" / "mock-alert-generator.py"


def load_mag():
    sys.path.insert(0, str(MAG_PATH.parent))
    spec = importlib.util.spec_from_file_location("mag", str(MAG_PATH))
    mag = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mag)
    return mag


def test_mock_alert_generator_help():
    import subprocess
    result = subprocess.run(
        ["python3", str(MAG_PATH), "--help"],
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0
    assert "--indexer" in result.stdout
    assert "--count" in result.stdout
    assert "--rule" in result.stdout


def test_alert_templates_cover_all_20_rules():
    mag = load_mag()
    assert len(mag.ALERT_TEMPLATES) == 20
    for i in range(1, 21):
        rule_id = f"WZ-S{i:03d}"
        assert rule_id in mag.ALERT_TEMPLATES, f"Missing template for {rule_id}"


def test_every_template_has_required_fields():
    mag = load_mag()
    required = ["rule.id", "rule.level", "rule.description",
                "rule.mitre.id", "rule.mitre.tactic"]
    for rule_id, tpl in mag.ALERT_TEMPLATES.items():
        for field in required:
            assert field in tpl, f"{rule_id} missing {field}"


def test_rule_ids_are_in_expected_range():
    """All Wazuh rule IDs should be in 100100..100119 (WZ-S001..WZ-S020 mapping).
    IDs are stored as strings to match Elasticsearch field conventions."""
    mag = load_mag()
    for rule_id, tpl in mag.ALERT_TEMPLATES.items():
        rid = int(tpl["rule.id"])
        assert 100100 <= rid <= 100119, f"{rule_id} has rule.id {rid} outside 100100..100119"


def test_critical_rules_have_level_12():
    """WZ-S010 (LSASS), WZ-S013 (SMB admin$), WZ-S016 (ransomware), WZ-S017 (recovery inhibit)
    must be severity Critical (level 12)."""
    mag = load_mag()
    critical_rules = ["WZ-S010", "WZ-S013", "WZ-S016", "WZ-S017"]
    for rule_id in critical_rules:
        assert mag.ALERT_TEMPLATES[rule_id]["rule.level"] == 12, \
            f"{rule_id} should be Critical (level 12)"


def test_mitre_tags_match_proposal_table():
    """Spot-check that the MITRE technique IDs match the proposal Table 6.1."""
    mag = load_mag()
    expected = {
        "WZ-S001": "T1078.004",
        "WZ-S002": "T1190",
        "WZ-S003": "T1059.001",
        "WZ-S010": "T1003.001",
        "WZ-S013": "T1021.002",
        "WZ-S016": "T1486",
        "WZ-S017": "T1490",
        "WZ-S020": "T1567.002",
    }
    for rule_id, expected_mitre in expected.items():
        actual = mag.ALERT_TEMPLATES[rule_id]["rule.mitre.id"]
        assert actual == expected_mitre, f"{rule_id}: expected {expected_mitre}, got {actual}"


def test_build_alert_returns_complete_document():
    mag = load_mag()
    alert = mag.build_alert("WZ-S010", "win-workst-04")
    assert alert["agent.name"] == "win-workst-04"
    assert str(alert["rule.id"]) == "100109"
    assert alert["rule.mitre.id"] == "T1003.001"
    assert "@timestamp" in alert
    assert "agent.id" in alert
    assert "rule.groups" in alert
    assert "credential_access" in alert["rule.groups"]


def test_materialize_resolves_callables():
    """Callable field values should be invoked and replaced with concrete values."""
    mag = load_mag()
    tpl = {"rule.id": 99999, "srcuser": lambda: "resolved_user"}
    out = mag.materialize(tpl)
    assert out["srcuser"] == "resolved_user"
    assert out["rule.id"] == 99999  # non-callable values are passed through


def test_mock_alert_generator_fails_gracefully_on_bad_host():
    """The script should exit non-zero if the indexer is unreachable."""
    import subprocess
    result = subprocess.run(
        ["python3", str(MAG_PATH),
         "--indexer", "nonexistent-host.invalid",
         "--port", "9200",
         "--interval", "0",
         "--count", "1"],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode != 0
    assert "cannot connect" in result.stderr.lower() or "error" in result.stderr.lower()
