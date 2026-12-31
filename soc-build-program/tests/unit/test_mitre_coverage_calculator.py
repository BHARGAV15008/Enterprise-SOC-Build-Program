"""
tests/unit/test_mitre_coverage_calculator.py

Unit tests for the MITRE coverage calculator. Runs without needing sigma-cli
installed (the calculator parses Sigma YAML directly via PyYAML).
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path("/home/z/my-project/download/soc-build-program")
CALC = ROOT / "scripts" / "python" / "mitre-coverage-calculator.py"
SIGMA_DIR = ROOT / "sigma" / "rules"


def test_sigma_dir_has_20_rules():
    rules = list(SIGMA_DIR.rglob("*.yml"))
    assert len(rules) == 20, f"Expected 20 Sigma rules, found {len(rules)}"


def test_every_sigma_rule_has_mitre_tag():
    """Every Sigma rule must carry at least one attack.tXXXX[.XXX] tag."""
    for path in sorted(SIGMA_DIR.rglob("*.yml")):
        with path.open() as f:
            doc = yaml.safe_load(f)
        tags = doc.get("tags", [])
        tech_tags = [t for t in tags if t.startswith("attack.t")]
        assert tech_tags, f"{path} has no MITRE technique tags"


def test_every_sigma_rule_has_valid_uuid_id():
    """Every Sigma rule must have a stable UUID `id` field for tracking."""
    for path in sorted(SIGMA_DIR.rglob("*.yml")):
        with path.open() as f:
            doc = yaml.safe_load(f)
        rid = doc.get("id")
        assert rid is not None, f"{path} has no id"
        assert len(rid) == 36, f"{path} id is not a UUID: {rid}"
        assert rid.count("-") == 4, f"{path} id is not a UUID: {rid}"


def test_mitre_coverage_calculator_runs_and_passes(tmp_path: Path):
    """Run the calculator end-to-end against the actual Sigma catalog."""
    top20_path = tmp_path / "top20.json"
    customer_top20 = [
        "T1078.004", "T1190", "T1059.001", "T1059.004", "T1053.005",
        "T1547.001", "T1068", "T1027", "T1562.001", "T1003.001",
        "T1110.003", "T1087.002", "T1021.002", "T1005", "T1041",
        "T1486", "T1490", "T1071.001", "T1572", "T1567.002",
    ]
    top20_path.write_text(json.dumps(customer_top20))

    out_path = tmp_path / "coverage.json"
    result = subprocess.run(
        ["python3", str(CALC),
         "--sigma-dir", str(SIGMA_DIR),
         "--top20-customer", str(top20_path),
         "--output", str(out_path)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, f"calculator exited non-zero:\n{result.stderr}"
    assert out_path.exists(), "coverage-report.json was not written"

    report = json.loads(out_path.read_text())
    assert report["sigma_rule_count"] == 20, f"Expected 20 rules, got {report['sigma_rule_count']}"
    assert report["covered_count"] == 20, f"Expected 20 covered, got {report['covered_count']}"
    assert report["coverage_pct"] == 100.0
    assert report["verdict"] == "PASS"
    assert report["uncovered_techniques"] == []


def test_mitre_coverage_calculator_detects_gap(tmp_path: Path):
    """If we drop one Sigma rule from the catalog, coverage should drop to 19/20."""
    top20_path = tmp_path / "top20.json"
    customer_top20 = ["T1003.001"]  # LSASS rule
    top20_path.write_text(json.dumps(customer_top20))

    # Use a minimal Sigma dir with no rules
    empty_dir = tmp_path / "empty-sigma"
    empty_dir.mkdir()

    out_path = tmp_path / "coverage.json"
    result = subprocess.run(
        ["python3", str(CALC),
         "--sigma-dir", str(empty_dir),
         "--top20-customer", str(top20_path),
         "--output", str(out_path)],
        capture_output=True, text=True, timeout=15,
    )
    # Exit code 1 means verdict=FAIL (coverage < target)
    assert result.returncode == 1, "expected FAIL verdict for 0% coverage"
    report = json.loads(out_path.read_text())
    assert report["covered_count"] == 0
    assert report["coverage_pct"] == 0.0
    assert report["verdict"] == "FAIL"
    assert "T1003.001" in report["uncovered_techniques"]


def test_parse_mitre_tags_helper():
    """The internal MITRE-tag parser should handle dotted sub-techniques."""
    sys.path.insert(0, str(CALC.parent))
    import importlib.util
    spec = importlib.util.spec_from_file_location("calc", str(CALC))
    calc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(calc)

    assert calc.parse_mitre_tags([]) == []
    assert calc.parse_mitre_tags(["attack.t1078"]) == ["T1078"]
    assert calc.parse_mitre_tags(["attack.t1003.001"]) == ["T1003.001"]
    assert calc.parse_mitre_tags(["attack.t1078.004", "attack.t1562.001"]) == ["T1078.004", "T1562.001"]
    assert calc.parse_mitre_tags(["attack.initial_access", "attack.t1190"]) == ["T1190"]
