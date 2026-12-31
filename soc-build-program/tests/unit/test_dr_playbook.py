"""tests.unit.test_dr_playbook — Verify the DR Ansible playbook is valid YAML."""
from __future__ import annotations

import yaml
from pathlib import Path

import pytest


PLAYBOOK_PATH = Path("/home/z/my-project/download/soc-build-program/ansible/playbooks/cross-region-dr.yaml")


def _load_playbook() -> dict:
    """Load the playbook and return the first play as a dict."""
    content = PLAYBOOK_PATH.read_text()
    docs = list(yaml.safe_load_all(content))
    # The playbook is a YAML list of plays; skip None docs and find the first dict
    for doc in docs:
        if doc is None:
            continue
        if isinstance(doc, list) and len(doc) > 0:
            return doc[0]  # first play
        if isinstance(doc, dict):
            return doc
    return {}


def test_dr_playbook_exists():
    assert PLAYBOOK_PATH.exists(), f"DR playbook not found at {PLAYBOOK_PATH}"


def test_dr_playbook_is_valid_yaml():
    """The playbook must parse as valid YAML."""
    content = PLAYBOOK_PATH.read_text()
    docs = list(yaml.safe_load_all(content))
    assert len(docs) >= 1


def test_dr_playbook_has_correct_name():
    play = _load_playbook()
    assert play["name"] == "Deploy cross-region DR infrastructure"


def test_dr_playbook_targets_dr_site_group():
    play = _load_playbook()
    assert play["hosts"] == "dr_site"


def test_dr_playbook_has_become_privilege():
    play = _load_playbook()
    assert play["become"] is True


def test_dr_playbook_includes_es_config():
    """The playbook must configure Elasticsearch on DR nodes."""
    play = _load_playbook()
    tasks = play.get("tasks", [])
    task_names = [t.get("name", "") for t in tasks if isinstance(t, dict)]
    assert any("Elasticsearch" in n for n in task_names)


def test_dr_playbook_includes_timescaledb_replication():
    """The playbook must configure TimescaleDB streaming replication."""
    play = _load_playbook()
    tasks = play.get("tasks", [])
    task_names = [t.get("name", "") for t in tasks if isinstance(t, dict)]
    assert any("TimescaleDB" in n or "replication" in n.lower() for n in task_names)


def test_dr_playbook_includes_wazuh_standby():
    """The playbook must deploy a DR Wazuh manager."""
    play = _load_playbook()
    tasks = play.get("tasks", [])
    task_names = [t.get("name", "") for t in tasks if isinstance(t, dict)]
    assert any("Wazuh" in n for n in task_names)


def test_dr_playbook_includes_health_checks():
    """The playbook must verify DR stack health after deployment."""
    play = _load_playbook()
    tasks = play.get("tasks", [])
    task_names = [t.get("name", "") for t in tasks if isinstance(t, dict)]
    assert any("health" in n.lower() or "wait" in n.lower() or "verify" in n.lower() for n in task_names)


def test_dr_playbook_includes_redis_replica():
    """The playbook must configure Redis replication."""
    play = _load_playbook()
    tasks = play.get("tasks", [])
    task_names = [t.get("name", "") for t in tasks if isinstance(t, dict)]
    assert any("Redis" in n or "redis" in n for n in task_names)


def test_dr_playbook_writes_result_json():
    """The playbook must write a deployment result JSON."""
    play = _load_playbook()
    tasks = play.get("tasks", [])
    task_names = [t.get("name", "") for t in tasks if isinstance(t, dict)]
    assert any("report" in n.lower() or "result" in n.lower() for n in task_names)


def test_dr_playbook_has_handlers():
    """The playbook must define service restart handlers."""
    play = _load_playbook()
    handlers = play.get("handlers", [])
    assert len(handlers) >= 4  # ES, Postgres, Wazuh, Kibana, Redis
    handler_names = [h.get("name", "") for h in handlers if isinstance(h, dict)]
    assert "restart elasticsearch" in handler_names
    assert "restart postgresql" in handler_names
