from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base, Evidence
from app.database.repositories.search_repository import SearchRepository


def test_same_event_across_pages_is_consolidated_and_keeps_stronger_effect() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    repository = SearchRepository(session=session)

    repository.ensure_source(
        {
            "id": "GURUPI_PREF",
            "code": "GURUPI_PREF",
            "name": "Prefeitura de Gurupi",
            "city": "Gurupi",
            "state": "TO",
            "entity_type": "PREF",
        }
    )
    repository.ensure_source(
        {
            "id": "GURUPI_DIARIO",
            "code": "GURUPI_DIARIO",
            "name": "Diário Oficial do Município de Gurupi",
            "city": "Gurupi",
            "state": "TO",
            "entity_type": "DIARY",
        }
    )

    search = repository.create_search(
        names=["VILMA TEREZINHA BERNARDES DE FREITAS GOMES"],
        start_date=datetime(2026, 8, 7),
        end_date=datetime(2026, 8, 7),
        source_codes=["GURUPI_PREF"],
    )
    edition = repository.ensure_edition(
        "GURUPI_DIARIO",
        {
            "edition_id": "1546",
            "edition_number": "1541",
            "publication_date": datetime(2026, 8, 7),
            "original_url": "https://diariooficial.gurupi.to.gov.br/publicacoes/1546/visualizar",
            "file_url": "",
        },
    )

    first_publication = repository.ensure_publication(
        edition_id=edition.id,
        page="1",
        excerpt="Exoneração de servidor. VILMA TEREZINHA BERNARDES DE FREITAS GOMES.",
        original_url="https://diariooficial.gurupi.to.gov.br/publicacoes/1546/visualizar",
        category="EXONERATION",
    )
    first = repository.save_result(
        search_id=search.id,
        person_name="VILMA TEREZINHA BERNARDES DE FREITAS GOMES",
        source_code="GURUPI_PREF",
        original_name="VILMA TEREZINHA BERNARDES DE FREITAS GOMES",
        found_name="VILMA TEREZINHA BERNARDES DE FREITAS GOMES",
        normalized_found_name="VILMA TEREZINHA BERNARDES DE FREITAS GOMES",
        match_type="EXACT",
        similarity=1.0,
        category="EXONERATION",
        act_effect="UNKNOWN",
        publication_date=datetime(2026, 8, 7),
        page="1",
        excerpt="Exoneração de servidor. VILMA TEREZINHA BERNARDES DE FREITAS GOMES.",
        original_url="https://diariooficial.gurupi.to.gov.br/publicacoes/1546/visualizar",
        edition_id=edition.id,
        publication_id=first_publication.id,
    )

    second_publication = repository.ensure_publication(
        edition_id=edition.id,
        page="2",
        excerpt="Fica EXONERADA a pedido, VILMA TEREZINHA BERNARDES DE FREITAS GOMES.",
        original_url="https://diariooficial.gurupi.to.gov.br/publicacoes/1546/visualizar",
        category="EXONERATION",
    )
    second = repository.save_result(
        search_id=search.id,
        person_name="VILMA TEREZINHA BERNARDES DE FREITAS GOMES",
        source_code="GURUPI_PREF",
        original_name="VILMA TEREZINHA BERNARDES DE FREITAS GOMES",
        found_name="VILMA TEREZINHA BERNARDES DE FREITAS GOMES",
        normalized_found_name="VILMA TEREZINHA BERNARDES DE FREITAS GOMES",
        match_type="EXACT",
        similarity=1.0,
        category="EXONERATION",
        act_effect="REQUESTED",
        publication_date=datetime(2026, 8, 7),
        page="2",
        excerpt="Fica EXONERADA a pedido, VILMA TEREZINHA BERNARDES DE FREITAS GOMES.",
        original_url="https://diariooficial.gurupi.to.gov.br/publicacoes/1546/visualizar",
        edition_id=edition.id,
        publication_id=second_publication.id,
    )

    assert first.id == second.id

    first_evidence = repository.save_evidence(
        result_id=first.id,
        edition="1541",
        source="GURUPI_PREF",
        page="2",
        excerpt="Fica EXONERADA a pedido, VILMA TEREZINHA BERNARDES DE FREITAS GOMES.",
        original_url="https://diariooficial.gurupi.to.gov.br/publicacoes/1546/visualizar",
        file_hash="arquivo-1541",
    )
    repeated_evidence = repository.save_evidence(
        result_id=first.id,
        edition="1541",
        source="GURUPI_PREF",
        page="2",
        excerpt="Fica EXONERADA a pedido, VILMA TEREZINHA BERNARDES DE FREITAS GOMES.",
        original_url="https://diariooficial.gurupi.to.gov.br/publicacoes/1546/visualizar",
        file_hash="arquivo-1541",
    )
    session.commit()

    assert first_evidence.id == repeated_evidence.id
    assert session.query(Evidence).count() == 1

    stored = repository.list_results(search.id)
    assert len(stored) == 1
    assert stored[0].category == "EXONERATION"
    assert stored[0].act_effect == "REQUESTED"
    assert stored[0].page == "2"
    assert stored[0].publication_id == second_publication.id

    updated_search = repository.update_search(search.id, total_results=2)
    assert updated_search.total_results == 1
