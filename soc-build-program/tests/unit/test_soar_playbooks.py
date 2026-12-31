"""
tests/unit/test_soar_playbooks.py

Unit tests for the SOAR playbook + TheHive case template JSON files. Verifies
the SOAR workflows reference the correct Wazuh rule IDs and the case templates
have the required IR phases.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path("/home/z/my-project/download/soc-build-program")
SHUFFLE_DIR = ROOT / "soar" / "shuffle"
THEHIVE_DIR = ROOT / "soar" / "thehive" / "case_templates"


SHUFFLE_FILES = sorted(SHUFFLE_DIR.glob("*.json"))
THEHIVE_FILES = sorted(THEHIVE_DIR.glob("*.json"))


def test_soar_playbooks_count():
    assert len(SHUFFLE_FILES) == 2, f"Expected 2 Shuffle playbooks, found {len(SHUFFLE_FILES)}"


def test_thehive_case_templates_count():
    assert len(THEHIVE_FILES) == 5, f"Expected 5 TheHive case templates, found {len(THEHIVE_FILES)}"


@pytest.mark.parametrize("path", SHUFFLE_FILES, ids=lambda p: p.name)
def test_shuffle_playbook_structure(path: Path):
    """Every Shuffle playbook must define name, triggers, workflow steps, success_metric."""
    doc = json.loads(path.read_text())
    assert "name" in doc, f"{path} missing 'name'"
    assert "description" in doc, f"{path} missing 'description'"
    assert "triggers" in doc, f"{path} missing 'triggers'"
    assert "workflow" in doc, f"{path} missing 'workflow'"
    assert "success_metric" in doc, f"{path} missing 'success_metric'"

    triggers = doc["triggers"]
    assert len(triggers) >= 1, f"{path} has no triggers"
    for t in triggers:
        assert t["type"] == "wazuh_alert", f"{path} trigger type must be 'wazuh_alert'"
        assert "rule_ids" in t, f"{path} trigger missing rule_ids"
        assert len(t["rule_ids"]) > 0, f"{path} trigger has no rule_ids"
        for rid in t["rule_ids"]:
            assert isinstance(rid, int), f"{path} rule_id {rid} must be int"
            assert 100100 <= rid <= 100119, f"{path} rule_id {rid} out of expected range"

    workflow = doc["workflow"]
    assert len(workflow) >= 3, f"{path} workflow too short ({len(workflow)} steps)"
    for step in workflow:
        assert "step" in step, f"{path} step missing 'step' index"
        assert "name" in step, f"{path} step missing 'name'"
        assert "action" in step, f"{path} step missing 'action'"


@pytest.mark.parametrize("path", THEHIVE_FILES, ids=lambda p: p.name)
def test_thehive_case_template_structure(path: Path):
    """Every TheHive case template must define name, tasks, customFields, metrics.

    Not every incident type requires every IR phase — e.g., ATO templates have
    no "preserve" phase (no disk image to capture) and no "recovery" phase
    (account restoration is containment, not recovery). The required core
    phases are: triage + contain + scope + comms.
    """
    doc = json.loads(path.read_text())
    assert "name" in doc, f"{path} missing 'name'"
    assert "description" in doc, f"{path} missing 'description'"
    assert "severity" in doc, f"{path} missing 'severity'"
    assert "tlp" in doc, f"{path} missing 'tlp'"
    assert "tasks" in doc, f"{path} missing 'tasks'"
    assert "customFields" in doc, f"{path} missing 'customFields'"
    assert "metrics" in doc, f"{path} missing 'metrics'"

    tasks = doc["tasks"]
    assert len(tasks) >= 10, f"{path} has only {len(tasks)} tasks (expected >= 10)"
    for t in tasks:
        assert "title" in t, f"{path} task missing 'title'"
        assert "group" in t, f"{path} task missing 'group'"

    # The 4 mandatory core IR phases (triage + contain + scope + comms).
    # Recovery/preserve are optional depending on incident type.
    groups = {t["group"] for t in tasks}
    required_groups = {"triage", "contain", "scope", "comms"}
    missing = required_groups - groups
    assert not missing, f"{path} missing core IR phases: {missing}"


def test_auto_isolate_playbook_targets_critical_rules():
    """The auto-isolate-host playbook must fire on LSASS, SMB admin$, ransomware, recovery-inhibit."""
    doc = json.loads((SHUFFLE_DIR / "auto-isolate-host.json").read_text())
    rule_ids = set()
    for t in doc["triggers"]:
        rule_ids.update(t["rule_ids"])
    # 100109 (LSASS), 100112 (SMB admin$), 100115 (ransomware), 100116 (recovery inhibit)
    assert {100109, 100112, 100115, 100116}.issubset(rule_ids), \
        f"auto-isolate must target Critical rules, got {rule_ids}"


def test_disable_ad_account_playbook_targets_cred_rules():
    """The disable-ad-account playbook must fire on password spraying + LSASS access."""
    doc = json.loads((SHUFFLE_DIR / "disable-ad-account.json").read_text())
    rule_ids = set()
    for t in doc["triggers"]:
        rule_ids.update(t["rule_ids"])
    # 100110 (password spray) + 100111 (LSASS) — the cred-theft pair
    assert {100110, 100111}.issubset(rule_ids), \
        f"disable-ad-account must target credential rules, got {rule_ids}"
