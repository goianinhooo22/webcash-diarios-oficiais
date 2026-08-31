from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base
from app.database.repositories.search_repository import SearchRepository
from app.services.candidate_discovery import discover_retirement_candidates
from app.services.retirement_act_extractor import RetirementActExtractor
from app.services.search_service import SearchService


@pytest.mark.parametrize(
    ("text", "expected_name"),
    [
        (
            "PORTARIA 10/2026\nArt. 1º APOSENTAR MARIA DE FÁTIMA COELHO NUNES, "
            "matrícula 123, no cargo de professora, com proventos integrais.",
            "MARIA DE FÁTIMA COELHO NUNES",
        ),
        (
            "PORTARIA 11/2026\nCONCEDER aposentadoria voluntária à servidora "
            "MARIA BENEDITA DOS SANTOS, matrícula 456, com proventos integrais.",
            "MARIA BENEDITA DOS SANTOS",
        ),
        (
            "DECRETO 12/2026\nFica aposentado o servidor JOÃO DA SILVA, "
            "matrícula 789, no cargo efetivo.",
            "JOÃO DA SILVA",
        ),
    ],
)
def test_extractor_returns_only_the_identified_retiree(text: str, expected_name: str) -> None:
    acts = RetirementActExtractor().extract(text)

    assert [act.name for act in acts] == [expected_name]


@pytest.mark.parametrize(
    "text",
    [
        "INDEFERIR o pedido de aposentadoria da servidora MARIA TESTE DA SILVA.",
        "Fica revogada a aposentadoria concedida ao servidor JOÃO TESTE DOS SANTOS.",
        "Relatório de estudo dos requisitos para aposentadoria dos servidores municipais.",
    ],
)
def test_extractor_rejects_non_grants_and_generic_mentions(text: str) -> None:
    assert RetirementActExtractor().extract(text) == []


def test_extractor_finds_multiple_retirees_even_when_html_has_no_line_breaks() -> None:
    acts = RetirementActExtractor().extract(
        "PORTARIA 20. APOSENTAR ANA MARIA DOS SANTOS, matrícula 1, no cargo efetivo. "
        "PORTARIA 21. APOSENTAR JOÃO CARLOS DA SILVA, matrícula 2, no cargo efetivo."
    )

    assert [act.name for act in acts] == ["ANA MARIA DOS SANTOS", "JOÃO CARLOS DA SILVA"]


def test_candidate_discovery_merges_retirement_terms_by_edition() -> None:
    class Adapter:
        remote_search_authoritative = True

        def __init__(self) -> None:
            self.queries: list[str] = []

        def search_remote(self, query: str, start: str, end: str):
            self.queries.append(query)
            assert (start, end) == ("01/03/2026", "31/03/2026")
            return [{"edition_id": "100", "content_text": query}]

    adapter = Adapter()
    candidates = discover_retirement_candidates(
        adapter,
        datetime(2026, 3, 1),
        datetime(2026, 3, 31),
    )

    assert [item["edition_id"] for item in candidates] == ["100"]
    assert adapter.queries == ["APOSENTADORIA", "APOSENTAR", "APOSENTADO", "APOSENTADA"]


def test_candidate_discovery_lists_the_month_for_local_only_sources() -> None:
    class Adapter:
        local_fallback_only = True

        def search_remote(self, query: str, start: str, end: str):
            raise AssertionError("A busca textual remota não deve ser usada")

        def list_editions(self, start: str, end: str):
            assert (start, end) == ("01/04/2026", "30/04/2026")
            return [{"edition_id": "200"}]

    candidates = discover_retirement_candidates(
        Adapter(),
        datetime(2026, 4, 1),
        datetime(2026, 4, 30),
    )

    assert [item["edition_id"] for item in candidates] == ["200"]


def test_monthly_search_uses_one_selected_convenio_and_persists_only_retirements(
    monkeypatch,
) -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    repository = SearchRepository(session=session)

    class Adapter:
        def get_source_info(self):
            return {
                "id": "PALMAS_DIARIO",
                "code": "PALMAS_DIARIO",
                "name": "Diário Oficial de Palmas",
            }

        def normalize_metadata(self, raw):
            return dict(raw)

        def download_edition(self, edition_id):
            raise AssertionError("O conteúdo oficial já foi fornecido pelo adapter")

    adapter = Adapter()
    candidate = {
        "edition_id": "5000",
        "edition_number": "5000",
        "publication_date": datetime(2028, 2, 15),
        "original_url": "https://example.test/diario/5000",
        "content_page": "4",
        "content_text": (
            "PORTARIA Nº 20/2028\nArt. 1º APOSENTAR ANA MARIA DOS SANTOS, "
            "matrícula 321, no cargo de professora, com proventos integrais.\n"
            "Art. 2º NOMEAR CARLOS TESTE DA SILVA para cargo em comissão."
        ),
    }

    monkeypatch.setattr("app.services.search_service.get_adapter", lambda _code: adapter)
    monkeypatch.setattr(
        "app.services.search_service.discover_retirement_candidates",
        lambda current_adapter, start, end: [candidate],
    )

    service = SearchService(repository=repository)
    search = service.create_monthly_retirement_search("2028-02", "PALMAS_PREF")
    processed = service.process_search(search.id)
    results = repository.list_results(search.id)
    people = repository.list_search_people(search.id)
    sources = repository.get_search_sources(search.id)

    assert search.search_type == "MONTHLY_RETIREMENT"
    assert search.start_date == datetime(2028, 2, 1)
    assert search.end_date == datetime(2028, 2, 29)
    assert [source.source_id for source in sources] == ["PALMAS_PREF"]
    assert processed.status == "COMPLETED"
    assert processed.total_results == 1
    assert [person.name for person in people] == ["ANA MARIA DOS SANTOS"]
    assert [result.category for result in results] == ["RETIREMENT"]
    assert results[0].source_id == "PALMAS_PREF"


@pytest.mark.parametrize("month", ["", "2026", "2026-13", "31/01/2026"])
def test_monthly_search_rejects_invalid_month(month: str) -> None:
    service = SearchService(repository=object())

    with pytest.raises(ValueError, match="month"):
        service.create_monthly_retirement_search(month, "PALMAS_PREF")
