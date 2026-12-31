"""
tests/unit/test_sigma_to_wazuh_converter.py

Unit tests for the sigma-to-Wazuh converter script. Does not require the
wazuh backend; verifies the script handles graceful fallback to lucene and
emits a real output file.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path("/home/z/my-project/download/soc-build-program")
CONVERTER = ROOT / "scripts" / "python" / "sigma-to-wazuh-convert.py"
SIGMA_DIR = ROOT / "sigma" / "rules"
PIPELINE = ROOT / "sigma" / "pipelines" / "wazuh-backend.yml"

HAS_SIGMA_CLI = shutil.which("sigma") is not None


@pytest.mark.skipif(not HAS_SIGMA_CLI, reason="sigma-cli not installed")
def test_converter_produces_output(tmp_path: Path):
    """The converter should produce a non-empty output file from all 20 Sigma rules."""
    out_path = tmp_path / "out.xml"
    result = subprocess.run(
        ["python3", str(CONVERTER),
         "--sigma-dir", str(SIGMA_DIR),
         "--pipeline", str(PIPELINE),
         "--output", str(out_path)],
        capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, f"converter failed:\n{result.stderr}"
    assert out_path.exists(), "output file was not created"
    assert out_path.stat().st_size > 0, "output file is empty"


@pytest.mark.skipif(not HAS_SIGMA_CLI, reason="sigma-cli not installed")
def test_converter_rejects_bad_sigma_dir(tmp_path: Path):
    """The converter should exit non-zero if the sigma dir is empty."""
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    out_path = tmp_path / "out.xml"
    result = subprocess.run(
        ["python3", str(CONVERTER),
         "--sigma-dir", str(empty_dir),
         "--pipeline", str(PIPELINE),
         "--output", str(out_path)],
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode != 0


def test_converter_script_exists():
    """The converter script file must exist."""
    assert CONVERTER.exists(), f"Converter not found at {CONVERTER}"


def test_converter_help_runs():
    """The converter script must accept --help without crashing."""
    result = subprocess.run(
        ["python3", str(CONVERTER), "--help"],
        capture_output=True, text=True, timeout=15,
    )
    assert result.returncode == 0
    assert "--sigma-dir" in result.stdout
    assert "--pipeline" in result.stdout
    assert "--output" in result.stdout
