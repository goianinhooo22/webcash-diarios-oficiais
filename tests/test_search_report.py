from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base
from app.database.repositories.search_repository import SearchRepository
from app.services.search_service import SearchService


def _service_with_search() -> tuple[SearchService, SearchRepository, str]:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    repository.ensure_source(
        {
            "id": "PALMAS_PREF",
            "code": "PALMAS_PREF",
            "name": "Prefeitura de Palmas",
            "city": "Palmas",
            "state": "TO",
            "entity_type": "DIARY",
            "official_url": "https://diariooficial.palmas.to.gov.br/",
            "adapter_name": "PalmasAdapter",
        }
    )
    search = repository.create_search(
        names=["ANICE DE SOUZA MOURA", "GILMAR BARBOSA"],
        start_date=datetime(2026, 2, 12),
        end_date=datetime(2026, 2, 13),
        source_codes=["PALMAS_PREF"],
    )
    repository.update_search_source(search.id, "PALMAS_PREF", status="COMPLETED")
    service = SearchService(repository=repository)
    return service, repository, search.id


def test_report_keeps_people_without_relevant_event() -> None:
    service, repository, search_id = _service_with_search()
    repository.save_result(
        search_id=search_id,
        person_name="ANICE DE SOUZA MOURA",
        source_code="PALMAS_PREF",
        original_name="ANICE DE SOUZA MOURA",
        found_name="ANICE DE SOUZA MOURA",
        normalized_found_name="ANICE DE SOUZA MOURA",
        match_type="NORMALIZED",
        similarity=1.0,
        category="EXONERATION",
        act_effect="REQUESTED",
        publication_date=datetime(2026, 2, 12),
        page="14",
        excerpt="Art. 1º É exonerada, a pedido, ANICE DE SOUZA MOURA",
        original_url="https://diariooficial.palmas.to.gov.br/download/diario/4126/",
        edition_id="PALMAS_PREF:4126",
        publication_id="publication-test",
    )
    repository._session.commit()

    rows = service.build_report_rows(search_id)

    assert len(rows) == 2
    assert rows[0]["nome"] == "ANICE DE SOUZA MOURA"
    assert rows[0]["status"] == "EXONERADO(A) - A PEDIDO"
    assert rows[1]["nome"] == "GILMAR BARBOSA"
    assert rows[1]["status"] == "SEM_EVENTO_RELEVANTE"


def test_report_does_not_claim_no_event_when_source_is_incomplete() -> None:
    service, repository, search_id = _service_with_search()
    repository.update_search_source(
        search_id,
        "PALMAS_PREF",
        status="PARTIAL",
        error_type="TIMEOUT",
        error_message="timeout",
    )

    rows = service.build_report_rows(search_id)

    assert rows[0]["status"] == "PESQUISA_INCOMPLETA"
    assert rows[1]["status"] == "PESQUISA_INCOMPLETA"


def test_publication_id_is_stable_for_same_publication() -> None:
    _, repository, _ = _service_with_search()
    repository.ensure_edition(
        "PALMAS_PREF",
        {
            "edition_id": "4126",
            "edition_number": "4126",
            "publication_date": datetime(2026, 2, 12),
            "original_url": "https://example.test/4126",
            "file_url": "https://example.test/4126.pdf",
        },
    )

    first = repository.ensure_publication(
        edition_id="PALMAS_PREF:4126",
        page="14",
        excerpt="Art. 1º É exonerada, a pedido, ANICE DE SOUZA MOURA",
        original_url="https://example.test/4126.pdf",
        category="EXONERATION",
    )
    second = repository.ensure_publication(
        edition_id="PALMAS_PREF:4126",
        page="14",
        excerpt="Art. 1º É exonerada, a pedido, ANICE DE SOUZA MOURA",
        original_url="https://example.test/4126.pdf",
        category="EXONERATION",
    )

    assert first.id == second.id
    assert first.id.startswith("publication-")
