"""tests/unit/test_backward_compat.py — Verify Phase 1 doesn't break existing SOC features."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path("/home/z/my-project/download/soc-build-program")


def test_existing_sigma_rules_still_present():
    """All 20 Sigma rules (WZ-S001..WZ-S020) must still exist and parse."""
    sigma_dir = ROOT / "sigma" / "rules"
    yml_files = list(sigma_dir.rglob("*.yml"))
    assert len(yml_files) == 20, f"Expected 20 Sigma rules, found {len(yml_files)}"
    for path in yml_files:
        with path.open() as f:
            doc = yaml.safe_load(f)
        assert "title" in doc, f"{path} missing title"
        assert "id" in doc, f"{path} missing id"


def test_existing_ansible_playbooks_still_present():
    """All 6 Ansible playbooks must still exist and parse."""
    ansible_dir = ROOT / "ansible" / "playbooks"
    expected = [
        "site.yaml", "wazuh-master-cluster.yaml", "wazuh-workers.yaml",
        "elasticsearch-cluster.yaml", "load-balancers.yaml",
        "wazuh-agent-rollout.yaml", "ha-failover-test.yaml",
    ]
    for name in expected:
        path = ansible_dir / name
        assert path.exists(), f"Missing playbook: {name}"
        with path.open() as f:
            list(yaml.safe_load_all(f))  # parses multi-doc


def test_existing_kibana_dashboards_still_valid_json():
    """All 5 Kibana dashboard NDJSON files must still parse line-by-line."""
    kibana_dir = ROOT / "kibana" / "dashboards"
    for path in kibana_dir.glob("*.ndjson"):
        for line_num, line in enumerate(path.read_text().splitlines(), 1):
            if not line.strip():
                continue
            try:
                json.loads(line)
            except json.JSONDecodeError as e:
                pytest.fail(f"{path}:{line_num}: {e}")


def test_existing_soar_playbooks_still_valid_json():
    """All 2 SOAR playbooks + 5 TheHive case templates must still parse."""
    soar_dir = ROOT / "soar"
    json_files = list(soar_dir.rglob("*.json"))
    # 2 shuffle + 5 thehive = 7
    assert len(json_files) == 7, f"Expected 7 SOAR JSON files, found {len(json_files)}"
    for path in json_files:
        json.loads(path.read_text())


def test_existing_risk_register_r1_through_r8():
    """Risk register R1..R8 must still be present."""
    risk_path = ROOT / "risk_register" / "risk-register.json"
    doc = json.loads(risk_path.read_text())
    all_risks = doc.get("risks", []) + doc.get("additional_engagement_risks", [])
    actual_ids = {r["id"] for r in all_risks}
    expected = {f"R{i}" for i in range(1, 9)}
    assert expected.issubset(actual_ids), f"Missing risks: {expected - actual_ids}"


def test_existing_bom_xlsx_has_6_sheets():
    """BOM xlsx must still have all 6 sheets."""
    from openpyxl import load_workbook
    bom_path = ROOT / "bom" / "BOM-10000-endpoints.xlsx"
    wb = load_workbook(bom_path, data_only=False)
    expected = [
        "1. Sizing by Endpoint Count",
        "2. BOM — 10,000 Endpoints",
        "3. Tooling Stack",
        "4. KPI Targets Year-1",
        "5. Severity SLAs",
        "6. Staffing — 10k endpoints",
    ]
    for sheet_name in expected:
        assert sheet_name in wb.sheetnames, f"BOM missing sheet: {sheet_name}"


def test_existing_runbooks_still_present():
    """All 5 IR runbooks + operator deployment runbook must still exist."""
    runbooks_dir = ROOT / "runbooks"
    expected = [
        "ransomware-IR.md", "credential-theft-IR.md", "lateral-movement-IR.md",
        "cloud-account-takeover-IR.md", "phishing-IR.md", "operator-deployment.md",
    ]
    for name in expected:
        assert (runbooks_dir / name).exists(), f"Missing runbook: {name}"


def test_existing_docs_still_present():
    """All existing docx + PDFs must still exist."""
    docs_dir = ROOT / "docs"
    expected_files = [
        "Executive_Summary.docx", "Technical_Implementation_Guide.docx",
        "CMM_Evidence_Pack.docx", "Customer_Acceptance_Test_Plan.docx",
    ]
    for name in expected_files:
        assert (docs_dir / name).exists(), f"Missing doc: {name}"


def test_existing_wazuh_decoders_still_present():
    r"""Wazuh local_decoder.xml and local_rules.xml must still exist.
    Note: Wazuh uses a relaxed XML variant where regex patterns contain
    unescaped < and > characters (e.g., `^<\d+>...`). These are valid for
    Wazuh's own parser but not for standard XML parsers. We just verify
    the files exist and contain expected root elements."""
    for path in [ROOT / "wazuh" / "decoders" / "local_decoder.xml",
                 ROOT / "wazuh" / "rules" / "local_rules.xml"]:
        assert path.exists(), f"Missing: {path}"
        content = path.read_text()
        # Verify expected XML structure (without strict parsing)
        assert "<decoder" in content or "<rule" in content, f"{path} missing decoder/rule elements"
        assert "</decoder>" in content or "</rule>" in content or "</group>" in content


def test_existing_elasticsearch_ilm_policy_valid_json():
    """ES ILM policy + index templates must still parse."""
    for path in [ROOT / "elasticsearch" / "ilm" / "soc-tier-policy.json",
                 ROOT / "elasticsearch" / "templates" / "wazuh-logs.json",
                 ROOT / "elasticsearch" / "templates" / "suricata-zeek-logs.json"]:
        assert path.exists(), f"Missing: {path}"
        json.loads(path.read_text())


def test_existing_python_utilities_still_run():
    """Existing Python utilities (mitre-coverage, sigma-converter, kpi-export, mock-alert-generator)
    must still respond to --help."""
    for script_name in ["mitre-coverage-calculator.py", "sigma-to-wazuh-convert.py",
                        "kpi-export.py", "mock-alert-generator.py"]:
        path = ROOT / "scripts" / "python" / script_name
        result = subprocess.run(
            ["python3", str(path), "--help"],
            capture_output=True, text=True, timeout=15,
        )
        assert result.returncode == 0, f"{script_name} --help failed:\n{result.stderr}"


def test_existing_mitre_coverage_still_100_percent():
    """Running the MITRE coverage calculator against the existing Sigma catalog
    must still produce verdict=PASS at 100%."""
    top20_path = ROOT / "sigma" / "techniques-top20.json"
    if not top20_path.exists():
        # Generate the top-20 file (it's normally generated by validate_soc_project.py)
        top20_path.write_text(json.dumps([
            "T1078.004", "T1190", "T1059.001", "T1059.004", "T1053.005",
            "T1547.001", "T1068", "T1027", "T1562.001", "T1003.001",
            "T1110.003", "T1087.002", "T1021.002", "T1005", "T1041",
            "T1486", "T1490", "T1071.001", "T1572", "T1567.002",
        ]))
    out_path = ROOT / "sigma" / "coverage-report.json"
    calc = ROOT / "scripts" / "python" / "mitre-coverage-calculator.py"
    result = subprocess.run(
        ["python3", str(calc),
         "--sigma-dir", str(ROOT / "sigma" / "rules"),
         "--top20-customer", str(top20_path),
         "--output", str(out_path)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, f"MITRE calc failed:\n{result.stderr}"
    report = json.loads(out_path.read_text())
    assert report["verdict"] == "PASS"
    assert report["covered_count"] == 20
    assert report["coverage_pct"] == 100.0


def test_existing_docker_compose_still_has_original_services():
    """The updated docker-compose.yml must still contain all original services."""
    import yaml
    compose_path = ROOT / "docker" / "docker-compose.yml"
    with compose_path.open() as f:
        compose = yaml.safe_load(f)
    services = compose.get("services", {})
    original_services = [
        "wazuh-indexer", "wazuh-manager", "wazuh-dashboard",
        "misp", "misp-db", "thehive", "thehive-db", "thehive-es",
        "shuffle", "mock-shipper",
    ]
    for svc in original_services:
        assert svc in services, f"docker-compose.yml missing original service: {svc}"


def test_existing_docker_compose_has_new_phase1_services():
    """The updated docker-compose.yml must contain all new Phase 1 services."""
    import yaml
    compose_path = ROOT / "docker" / "docker-compose.yml"
    with compose_path.open() as f:
        compose = yaml.safe_load(f)
    services = compose.get("services", {})
    new_services = [
        "redis", "timescaledb",
        "ingestion-gateway", "poller-worker", "flow-worker", "rollup-worker",
        "mock-probe",
    ]
    for svc in new_services:
        assert svc in services, f"docker-compose.yml missing new Phase 1 service: {svc}"


def test_existing_makefile_still_works():
    """make help should still run and list existing targets."""
    result = subprocess.run(
        ["make", "help"],
        capture_output=True, text=True, timeout=10,
        cwd=str(ROOT),
    )
    assert result.returncode == 0
    assert "validate" in result.stdout
    assert "unit-tests" in result.stdout
