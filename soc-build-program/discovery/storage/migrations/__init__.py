"""discovery.storage.migrations — Topology SQL migrations module."""
from pathlib import Path

MIGRATIONS_DIR = Path(__file__).parent

def list_migrations() -> list[Path]:
    """Return all SQL migration files in order."""
    return sorted(MIGRATIONS_DIR.glob("*.sql"))
