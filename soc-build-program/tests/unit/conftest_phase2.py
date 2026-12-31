"""tests.unit.conftest — Shared pytest fixtures for Phase 2 discovery tests."""
import sys
from pathlib import Path

# Add both the project root (for Phase 1 ingestion imports) and discovery module
ROOT = Path("/home/z/my-project/download/soc-build-program")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "discovery"))
