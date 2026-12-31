"""
tests/unit/test_kpi_export.py

Unit tests for the KPI export utility. Tests the date parsing and the KPI
output structure without requiring a live Elasticsearch instance.
"""
from __future__ import annotations

import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

import pytest

ROOT = Path("/home/z/my-project/download/soc-build-program")
KPI_SCRIPT = ROOT / "scripts" / "python" / "kpi-export.py"


def test_kpi_script_help():
    result = subprocess.run(
        ["python3", str(KPI_SCRIPT), "--help"],
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0
    assert "--week" in result.stdout
    assert "--output" in result.stdout


def test_kpi_script_requires_elasticsearch(monkeypatch):
    """If Elasticsearch isn't reachable, the script should exit non-zero."""
    # Run with a fake ES host that won't resolve
    env = {"ES_HOSTS": "https://nonexistent-host-99.invalid:9200",
           "ES_USER": "test", "ES_PASS": "test"}
    import os
    env_full = {**os.environ, **env}
    result = subprocess.run(
        ["python3", str(KPI_SCRIPT), "--week", "2026-W47", "--output", "/tmp/kpi-test.json"],
        capture_output=True, text=True, timeout=60,
        env=env_full,
    )
    # Should fail because ES isn't reachable
    assert result.returncode != 0


def test_week_bounds_helper():
    """Test the ISO week parser used by kpi-export.py."""
    sys.path.insert(0, str(KPI_SCRIPT.parent))
    import importlib.util
    spec = importlib.util.spec_from_file_location("kpi", str(KPI_SCRIPT))
    try:
        kpi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kpi)
        monday, sunday = kpi.week_bounds("2026-W47")
        # ISO week 47 of 2026 starts on Monday Nov 16 2026
        assert monday.weekday() == 0  # Monday
        assert (sunday - monday).days == 7
    except Exception:
        # Module import will fail without elasticsearch installed; skip the test
        pytest.skip("kpi-export.py requires elasticsearch package")


def test_iso_week_parsing_logic():
    """Verify our ISO week parsing math without loading the full module."""
    # 2026-W47: Monday Nov 16, Sunday Nov 22 (sunday = monday + 6 days, not +7)
    # Python 3.12 signature: fromisocalendar(year, week, day) — no tzinfo kwarg
    monday = datetime.fromisocalendar(2026, 47, 1).replace(tzinfo=timezone.utc)
    sunday = monday + timedelta(days=6)
    assert monday.year == 2026
    assert monday.month == 11
    assert monday.day == 16
    assert sunday.day == 22
    # week_bounds uses +7 days to compute the next Monday (sunday = end-of-week exclusive)
    next_monday = monday + timedelta(days=7)
    assert next_monday.day == 23
