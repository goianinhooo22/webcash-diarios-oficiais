from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import sys
from types import SimpleNamespace

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database.models import Base
from app.database.repositories.search_repository import SearchRepository
from app.services.search_service import SearchService


@dataclass(frozen=True)
class LiveCase:
    portal: str
    sources: tuple[str, str]
    name: str
    publication_date: date
    expected_result_source: str | None = None


CASES = (
    LiveCase(
        portal="Cariri do Tocantins",
        sources=("CARIRI_PREF", "CARIRI_PREV"),
        name="MAYSA NOBRE ALVES",
        publication_date=date(2026, 7, 9),
        expected_result_source="CARIRI_PREF",
    ),
    LiveCase(
        portal="São José dos Campos",
        sources=("SAO_JOSE_DOS_CAMPOS_PREF", "SAO_JOSE_DOS_CAMPOS_PREV"),
        name="MARIA BENEDITA DOS SANTOS",
        publication_date=date(2026, 8, 24),
        expected_result_source="SAO_JOSE_DOS_CAMPOS_PREV",
    ),
    LiveCase(
        portal="Formoso do Araguaia",
        sources=("FORMOSO_DO_ARAGUAIA_PREF", "FORMOSO_DO_ARAGUAIA_PREV"),
        name="MATHEUS HENRIQUE DE SOUSA VIEIRA",
        publication_date=date(2026, 8, 24),
        expected_result_source="FORMOSO_DO_ARAGUAIA_PREF",
    ),
    LiveCase(
        portal="Ariquemes",
        sources=("ARIQUEMES_PREF", "ARIQUEMES_PREV"),
        name="MARIA DO CARMO SOUZA DE SALES MELO",
        publication_date=date(2026, 8, 3),
    ),
    LiveCase(
        portal="Guaraí",
        sources=("GUARAI_PREF", "GUARAI_PREV"),
        name="MARIA DE FATIMA COELHO NUNES",
        publication_date=date(2026, 8, 24),
    ),
)


def main() -> int:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    service = SearchService(repository=SearchRepository(session=session))
    failures: list[str] = []

    for case in CASES:
        payload = SimpleNamespace(
            names=[case.name],
            start_date=case.publication_date,
            end_date=case.publication_date,
            sources=list(case.sources),
        )
        search = service.create_search(payload, run_processing=True)
        source_rows = service.get_search_sources(search.id)
        source_statuses = {str(row.source_id): str(row.status) for row in source_rows}
        results = service.list_results(search.id)
        result_summary = ", ".join(
            f"{row.source_id}:{row.category}" for row in results
        ) or "nenhum evento relevante"

        completed = all(source_statuses.get(code) == "COMPLETED" for code in case.sources)
        found_expected = case.expected_result_source is None or any(
            str(row.source_id) == case.expected_result_source for row in results
        )
        discovered = int(search.total_editions or 0) > 0
        passed = completed and discovered and found_expected
        print(
            f"{'PASS' if passed else 'FAIL'} | {case.portal} | "
            f"fontes={source_statuses} | edicoes={search.total_editions} | "
            f"resultados={result_summary}"
        )
        if not passed:
            failures.append(case.portal)

    if failures:
        print(f"LIVE_VALIDATION: FAIL - {', '.join(failures)}")
        return 1
    print("LIVE_VALIDATION: PASS - 10 escopos lógicos em 5 portais oficiais")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
