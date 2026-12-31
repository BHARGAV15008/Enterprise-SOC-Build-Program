"""
tests/unit/test_risk_register_and_bom.py

Unit tests for the risk register JSON and the BOM xlsx.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path("/home/z/my-project/download/soc-build-program")
RISK_REGISTER = ROOT / "risk_register" / "risk-register.json"
BOM = ROOT / "bom" / "BOM-10000-endpoints.xlsx"

EXPECTED_RISK_IDS = {f"R{i}" for i in range(1, 9)}  # R1..R8
EXPECTED_BOM_SHEETS = [
    "1. Sizing by Endpoint Count",
    "2. BOM — 10,000 Endpoints",
    "3. Tooling Stack",
    "4. KPI Targets Year-1",
    "5. Severity SLAs",
    "6. Staffing — 10k endpoints",
]


def test_risk_register_exists():
    assert RISK_REGISTER.exists()


def test_risk_register_has_r1_through_r8():
    """R1..R7 are in the main risks[] array; R8 is in additional_engagement_risks[]."""
    doc = json.loads(RISK_REGISTER.read_text())
    all_risks = doc.get("risks", []) + doc.get("additional_engagement_risks", [])
    actual_ids = {r["id"] for r in all_risks}
    missing = EXPECTED_RISK_IDS - actual_ids
    assert not missing, f"Risk register missing risks: {missing}"


def test_risk_register_has_required_fields():
    doc = json.loads(RISK_REGISTER.read_text())
    for r in doc["risks"]:
        for field in ["id", "title", "likelihood", "impact", "mitigation", "owner", "due_date"]:
            assert field in r, f"Risk {r.get('id')} missing field '{field}'"


def test_bom_xlsx_exists():
    assert BOM.exists()
    assert BOM.stat().st_size > 5000, "BOM file is suspiciously small"


def test_bom_has_all_6_sheets():
    from openpyxl import load_workbook
    wb = load_workbook(BOM, data_only=False)
    actual = set(wb.sheetnames)
    missing = set(EXPECTED_BOM_SHEETS) - actual
    assert not missing, f"BOM missing sheets: {missing}"


def test_bom_sizing_sheet_has_5_endpoint_rows():
    """The sizing sheet should have 5 rows for 5k/10k/15k/20k/25k endpoints."""
    from openpyxl import load_workbook
    wb = load_workbook(BOM, data_only=False)
    ws = wb["1. Sizing by Endpoint Count"]
    endpoints = [ws.cell(row=r, column=1).value for r in range(5, 10)]
    assert endpoints == [5000, 10000, 15000, 20000, 25000], \
        f"Sizing rows incorrect: {endpoints}"


def test_bom_staffing_sheet_total_is_20_fte():
    """The staffing sheet TOTAL row must be 20 FTE (per the proposal)."""
    from openpyxl import load_workbook
    wb = load_workbook(BOM, data_only=False)
    ws = wb["6. Staffing — 10k endpoints"]
    # Find the TOTAL row
    for r in range(1, ws.max_row + 1):
        if ws.cell(row=r, column=1).value == "TOTAL (target)":
            assert ws.cell(row=r, column=4).value == "20 FTE"
            return
    pytest.fail("TOTAL (target) row not found in staffing sheet")
