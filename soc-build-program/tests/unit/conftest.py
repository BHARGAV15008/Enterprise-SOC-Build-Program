"""
tests/unit/conftest.py — shared pytest fixtures for unit tests
"""
import sys
from pathlib import Path

ROOT = Path("/home/z/my-project/download/soc-build-program")

# Make the scripts/python dir importable so tests can import calc/kpi
sys.path.insert(0, str(ROOT / "scripts" / "python"))
