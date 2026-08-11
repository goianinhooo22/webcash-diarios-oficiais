from __future__ import annotations

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.engine import make_url

from app.core.config import settings


REQUIRED_BASE_TABLES = {
    "sources",
    "editions",
    "publications",
    "searches",
    "search_people",
    "search_sources",
    "search_results",
    "evidence",
}


def _sqlite_path() -> Path | None:
    url = make_url(settings.database_url)
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        return None
    path = Path(url.database)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def _legacy_database_problem() -> str | None:
    path = _sqlite_path()
    if path is None or not path.exists():
        return None

    engine = create_engine(settings.database_url)
    try:
        tables = set(inspect(engine).get_table_names())
    finally:
        engine.dispose()

    if not tables:
        return None
    if "alembic_version" not in tables:
        return "Banco SQLite antigo detectado sem controle do Alembic."

    missing = REQUIRED_BASE_TABLES - tables
    if missing:
        return f"Banco SQLite incompatível com o schema atual. Tabelas ausentes: {', '.join(sorted(missing))}."
    return None


def main() -> int:
    problem = _legacy_database_problem()
    if problem:
        path = _sqlite_path()
        print(f"DATABASE MIGRATION BLOCKED: {problem}")
        if path:
            print(f"Arquivo detectado: {path}")
        print("Como este projeto ainda está em desenvolvimento, faça backup se precisar dos dados e remova o diarios.db antigo antes de tentar novamente.")
        print("PowerShell: Remove-Item .\\diarios.db")
        return 2

    config = Config(str(PROJECT_ROOT / "alembic.ini"))
    command.upgrade(config, "head")
    print("Database schema is up to date (alembic upgrade head).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
