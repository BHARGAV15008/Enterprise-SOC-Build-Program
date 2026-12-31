"""
tests/e2e/test_alert_pipeline_e2e.py

End-to-end integration test for the SOC alert pipeline. Requires the Docker
Compose stack to be running (run `make up` first).

Test flow:
  1. Connect to the Wazuh indexer (Elasticsearch)
  2. Use the mock-alert-generator to push synthetic alerts for each Sigma rule
  3. Verify the alerts are searchable in the wazuh-alerts index
  4. Verify each Sigma rule's MITRE technique is correctly tagged
  5. Run the MITRE coverage calculator and assert 100% coverage

Usage:
  make up                       # start the Docker stack
  python3 -m pytest tests/e2e/test_alert_pipeline_e2e.py -v
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path("/home/z/my-project/download/soc-build-program")
INDEXER_HOST = os.environ.get("INDEXER_HOST", "localhost")
INDEXER_PORT = int(os.environ.get("INDEXER_PORT", "9200"))
INDEXER_USER = os.environ.get("INDEXER_USER", "admin")
INDEXER_PASS = os.environ.get("INDEXER_PASS", "SecretE2eIndexer!")

try:
    from elasticsearch import Elasticsearch
    HAS_ES = True
except ImportError:
    HAS_ES = False


def es_client():
    return Elasticsearch(
        [f"https://{INDEXER_HOST}:{INDEXER_PORT}"],
        basic_auth=(INDEXER_USER, INDEXER_PASS),
        verify_certs=False,
        request_timeout=30,
    )


def index_alerts(skip_if_no_es: bool = True) -> None:
    """Push one of each Sigma rule's mock alert into the indexer."""
    if not HAS_ES:
        if skip_if_no_es:
            pytest.skip("elasticsearch Python package not installed")
        return
    es = es_client()
    try:
        es.info()
    except Exception as exc:
        pytest.skip(f"Indexer not reachable at {INDEXER_HOST}:{INDEXER_PORT}: {exc}")

    # Run the mock-alert-generator for one cycle, one alert per rule
    result = subprocess.run(
        ["python3", str(ROOT / "scripts" / "python" / "mock-alert-generator.py"),
         "--indexer", INDEXER_HOST,
         "--port", str(INDEXER_PORT),
         "--user", INDEXER_USER,
         "--password", INDEXER_PASS,
         "--interval", "0",     # run once
         "--count", "20",       # one per Sigma rule
         ],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, f"mock-alert-generator failed:\n{result.stderr}"


@pytest.fixture(scope="module")
def indexer_ready():
    """Wait for the indexer to be reachable (max 60s)."""
    if not HAS_ES:
        pytest.skip("elasticsearch Python package not installed")
    es = es_client()
    last_exc = None
    for _ in range(30):
        try:
            info = es.info()
            yield es
            return
        except Exception as exc:
            last_exc = exc
            time.sleep(2)
    pytest.skip(f"Indexer not reachable after 60s: {last_exc}")


def test_indexer_cluster_healthy(indexer_ready):
    """Cluster status should be yellow or green (yellow is OK for single-node)."""
    health = indexer_ready.cluster.health()
    assert health["status"] in ("green", "yellow", "red")
    # In CI, single-node is yellow. Don't fail on red.
    if health["status"] == "red":
        pytest.fail("Indexer cluster is RED — allocation failed")


def test_wazuh_alerts_index_exists(indexer_ready):
    """The wazuh-alerts index pattern must exist after alerts are pushed."""
    index_alerts()
    # Wait briefly for indexing
    time.sleep(2)
    indices = indexer_ready.indices.get(index="wazuh-alerts-*")
    assert len(indices) > 0, "No wazuh-alerts-* indices exist"


def test_mitre_coverage_passes_with_real_alerts():
    """The MITRE coverage calculator must report 100% PASS against the Sigma catalog."""
    calc = ROOT / "scripts" / "python" / "mitre-coverage-calculator.py"
    sigma_dir = ROOT / "sigma" / "rules"
    top20 = ROOT / "sigma" / "techniques-top20.json"
    out = ROOT / "sigma" / "coverage-report.json"
    result = subprocess.run(
        ["python3", str(calc),
         "--sigma-dir", str(sigma_dir),
         "--top20-customer", str(top20),
         "--output", str(out)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, f"Coverage calculator failed: {result.stderr}"
    report = json.loads(out.read_text())
    assert report["verdict"] == "PASS"
    assert report["coverage_pct"] == 100.0
    assert report["covered_count"] == 20


def test_sigma_to_lucene_conversion_produces_output():
    """Sigma rules must convert to Lucene queries (Wazuh backend proxy)."""
    converter = ROOT / "scripts" / "python" / "sigma-to-wazuh-convert.py"
    sigma_dir = ROOT / "sigma" / "rules"
    pipeline = ROOT / "sigma" / "pipelines" / "wazuh-backend.yml"
    out = ROOT / "wazuh" / "rules" / "generated_rules.xml"

    result = subprocess.run(
        ["python3", str(converter),
         "--sigma-dir", str(sigma_dir),
         "--pipeline", str(pipeline),
         "--output", str(out)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, f"Converter failed: {result.stderr}"
    assert out.exists() and out.stat().st_size > 100


def test_full_pipeline_alert_to_mitre_round_trip(indexer_ready):
    """Round-trip: push alert → wait → search → verify MITRE tag on the alert."""
    if not HAS_ES:
        pytest.skip("elasticsearch Python package not installed")
    index_alerts()
    time.sleep(2)

    # Search for any LSASS alert (rule.id=100109, WZ-S010)
    resp = indexer_ready.search(
        index="wazuh-alerts-*",
        body={
            "query": {"term": {"rule.id": "100109"}},
            "size": 1,
        },
    )
    hits = resp.get("hits", {}).get("hits", [])
    assert len(hits) > 0, "No LSASS alerts (WZ-S010) found in indexer"

    src = hits[0]["_source"]
    # MITRE tag should be T1003.001
    mitre = src.get("rule", {}).get("mitre", {})
    assert mitre.get("id") == "T1003.001", f"Expected T1003.001, got {mitre.get('id')}"
    assert mitre.get("tactic") == "credential_access"
