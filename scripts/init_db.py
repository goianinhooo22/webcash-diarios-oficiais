from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.bootstrap.database import DatabaseManager, MigrationBlockedError
from app.bootstrap.manifest import default_state_directory
from app.core.config import settings


def main() -> int:
    manager = DatabaseManager(PROJECT_ROOT, settings.database_url, default_state_directory())
    inspection = manager.inspect()
    if inspection.classification.value == "COMPATIBLE":
        print("Database schema is already at the expected Alembic head.")
        return 0
    try:
        outcome = manager.apply_safe_migrations()
    except MigrationBlockedError as exc:
        print(f"DATABASE MIGRATION BLOCKED: {exc}")
        print("Nenhum banco foi apagado ou recriado. Execute: python -m app doctor")
        return 2
    for action in outcome.actions:
        print(action)
    print("Database schema is up to date and validated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
