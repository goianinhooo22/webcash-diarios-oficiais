from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.models import Base
from app.database.models.search_result import SearchResult
from app.database.repositories.search_repository import SearchRepository


def test_results_are_linked_to_the_correct_person() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    repository = SearchRepository(session=session)

    search = repository.create_search(
        names=["João Silva", "Maria Costa", "Carlos Souza"],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 31),
        source_codes=["PALMAS_PREF"],
    )

    repository.save_result(
        search_id=search.id,
        person_name="Maria Costa",
        source_code="PALMAS_PREF",
        original_name="Maria Costa",
        found_name="Maria Costa",
        normalized_found_name="MARIA COSTA",
        match_type="NORMALIZED",
        similarity=1.0,
        category="RETIREMENT",
        act_effect="GRANTED",
        publication_date=datetime(2026, 1, 15),
        page="3",
        excerpt="Maria Costa aposentadoria concedida",
        original_url="https://diariooficial.palmas.to.gov.br/",
        edition_id="4238",
        publication_id=None,
    )
    session.commit()

    stored = session.query(SearchResult).one()
    maria = repository.get_person(search.id, "Maria Costa")
    joao = repository.get_person(search.id, "João Silva")

    assert maria is not None
    assert joao is not None
    assert stored.person_id == maria.id
    assert stored.person_id != joao.id


def test_pending_search_can_only_be_claimed_once() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False, autocommit=False)()
    repository = SearchRepository(session=session)
    search = repository.create_search(
        names=["Maria Costa"],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 2),
        source_codes=["PALMAS_PREF"],
    )

    assert repository.claim_search(search.id) is True
    assert repository.claim_search(search.id) is False
    assert repository.get_search(search.id).status == "RUNNING"
