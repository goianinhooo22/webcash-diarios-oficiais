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

REQUIRED_PATHS = {
    "/api/health",
    "/api/searches",
    "/api/searches/retirements",
    "/api/searches/{search_id}",
    "/api/searches/{search_id}/results",
    "/api/results/{result_id}",
    "/api/results/{result_id}/review",
}


def _get_openapi_paths() -> set[str]:
    """Return public API paths using FastAPI's generated OpenAPI schema.

    Newer FastAPI versions may keep internal router wrapper objects in
    ``app.routes`` that do not expose a ``path`` attribute. The OpenAPI
    schema is the stable public representation we actually want to verify.
    """
    schema = app.openapi()
    raw_paths = schema.get("paths", {})
    if not isinstance(raw_paths, dict):
        return set()
    return {str(path) for path in raw_paths}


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

    paths = _get_openapi_paths()
    missing_paths = sorted(REQUIRED_PATHS - paths)
    if missing_paths:
        print(f"API_ROUTES: FAIL - missing: {', '.join(missing_paths)}")
        if paths:
            print(f"API_ROUTES_DISCOVERED: {', '.join(sorted(paths))}")
        return 1

    print("API_ROUTES: OK")
    print("LOCAL_SMOKE_TEST: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
