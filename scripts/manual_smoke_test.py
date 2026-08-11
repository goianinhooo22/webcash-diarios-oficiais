from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import inspect

from app.adapters.registry import list_sources
from app.database.session import engine
from app.main import app


REQUIRED_TABLES = {
    "sources",
    "editions",
    "publications",
    "searches",
    "search_people",
    "search_sources",
    "search_results",
    "evidence",
    "alembic_version",
}


def main() -> int:
    print(f"PYTHON: {sys.version.split()[0]}")
    print(f"FASTAPI_APP: {app.title} {app.version}")

    tables = set(inspect(engine).get_table_names())
    missing = sorted(REQUIRED_TABLES - tables)
    if missing:
        print(f"DATABASE: FAIL - missing tables: {', '.join(missing)}")
        print("Run: python scripts/init_db.py")
        return 1
    print("DATABASE: OK")

    sources = list_sources()
    if not sources:
        print("ADAPTER_REGISTRY: FAIL - no enabled source")
        return 1

    print("ADAPTER_REGISTRY: OK")
    for source in sources:
        print(f"SOURCE: {source.get('code')} - {source.get('name')}")

    paths = {route.path for route in app.routes}
    required_paths = {
        "/api/health",
        "/api/searches",
        "/api/searches/{search_id}",
        "/api/searches/{search_id}/results",
        "/api/results/{result_id}",
        "/api/results/{result_id}/review",
    }
    missing_paths = sorted(required_paths - paths)
    if missing_paths:
        print(f"API_ROUTES: FAIL - missing: {', '.join(missing_paths)}")
        return 1

    print("API_ROUTES: OK")
    print("LOCAL_SMOKE_TEST: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
