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


def test_search_can_be_cancelled_and_deleted_with_related_rows() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    search = repository.create_search(
        names=["Maria Costa"],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 31),
        source_codes=["GURUPI_PREF"],
    )
    search_id = search.id

    cancelled = repository.request_search_cancel(search_id)
    assert cancelled.status == "CANCEL_REQUESTED"
    assert repository.is_cancel_requested(search_id) is True

    repository.update_search_source(search_id, "GURUPI_PREF", status="CANCELLED")
    repository.update_search(search_id, status="CANCELLED")
    assert repository.delete_search(search_id) is True
    assert repository.get_search(search_id) is None
    assert repository.get_search_sources(search_id) == []
    assert repository.list_search_people(search_id) == []


def test_search_left_running_by_restart_is_recovered_as_cancelled() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    search = repository.create_search(
        names=["Maria Costa"],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 31),
        source_codes=["GURUPI_PREF"],
    )
    search_id = search.id
    repository.update_search(search_id, status="RUNNING", progress_percentage=42)
    repository.update_search_source(search_id, "GURUPI_PREF", status="RUNNING")

    assert repository.recover_interrupted_searches() == 1
    assert repository.get_search(search_id).status == "CANCELLED"
    source = repository.get_search_sources(search_id)[0]
    assert source.status == "CANCELLED"
    assert source.error_type == "APPLICATION_RESTARTED"
