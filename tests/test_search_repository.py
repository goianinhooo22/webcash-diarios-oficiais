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

    cancelled = repository.finalize_search_cancel(search_id)
    assert cancelled.status == "CANCELLED"
    assert repository.get_search_sources(search_id)[0].status == "CANCELLED"
    assert repository.get_search_tasks(search_id)[0].status == "CANCELLED"
    assert repository.delete_search(search_id) is True
    assert repository.get_search(search_id) is None
    assert repository.get_search_sources(search_id) == []
    assert repository.list_search_people(search_id) == []


def test_multiple_searches_can_be_deleted_without_removing_unselected_search() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    searches = [
        repository.create_search(
            names=[name],
            start_date=datetime(2026, 1, 1),
            end_date=datetime(2026, 1, 31),
            source_codes=["GURUPI_PREF"],
        )
        for name in ["Ana Costa", "Bia Lima", "Clara Souza"]
    ]
    for search in searches:
        repository.finalize_search_cancel(search.id)
    search_ids = [search.id for search in searches]

    deleted_ids = repository.delete_searches([search_ids[0], search_ids[2]])

    assert set(deleted_ids) == {search_ids[0], search_ids[2]}
    assert repository.get_search(search_ids[1]) is not None
    assert len(repository.list_searches()) == 1


def test_bulk_delete_rejects_active_searches_without_partial_deletion() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    active = repository.create_search(
        names=["Ana Costa"],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 31),
        source_codes=["GURUPI_PREF"],
    )
    terminal = repository.create_search(
        names=["Bia Lima"],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 31),
        source_codes=["GURUPI_PREF"],
    )
    repository.finalize_search_cancel(terminal.id)

    try:
        repository.delete_searches()
    except ValueError as exc:
        assert "andamento" in str(exc)
    else:
        raise AssertionError("A exclusão total não pode apagar uma pesquisa ativa")

    assert repository.get_search(active.id) is not None
    assert repository.get_search(terminal.id) is not None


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


def test_search_progress_never_moves_backwards() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    search = repository.create_search(
        names=["Maria Costa"],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 31),
        source_codes=["TOCANTINS_SECAD", "TOCANTINS_IGEPREV"],
    )

    repository.update_search(search.id, status="RUNNING", progress_percentage=49)
    repository.update_search(search.id, status="RUNNING", progress_percentage=5)

    assert repository.get_search(search.id).progress_percentage == 49


def test_resume_preserves_completed_name_and_resets_only_pending_work() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    repository = SearchRepository(session=Session())
    search = repository.create_search(
        names=["Ana Souza", "Beatriz Lima"],
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 31),
        source_codes=["GURUPI_PREF"],
    )
    tasks = repository.get_search_tasks(search.id)
    assert len(tasks) == 2

    repository.update_search_task(
        search.id,
        tasks[0].person_id,
        "GURUPI_PREF",
        status="COMPLETED",
        total_candidates=2,
        processed_candidates=2,
    )
    repository.update_search_task(
        search.id,
        tasks[1].person_id,
        "GURUPI_PREF",
        status="CANCELLED",
        total_candidates=3,
        processed_candidates=1,
    )
    repository.update_search_source(search.id, "GURUPI_PREF", status="CANCELLED")
    repository.update_search(search.id, status="CANCELLED", progress_percentage=60)

    resumed = repository.prepare_search_resume(search.id)
    resumed_tasks = repository.get_search_tasks(search.id)

    assert resumed.status == "PENDING"
    assert resumed.progress_percentage == 60
    assert [task.status for task in resumed_tasks] == ["COMPLETED", "PENDING"]
    assert resumed_tasks[0].processed_candidates == 2
    assert resumed_tasks[1].processed_candidates == 0
    assert repository.get_search_sources(search.id)[0].status == "PENDING"

    try:
        repository.prepare_search_resume(search.id)
    except ValueError as exc:
        assert "andamento" in str(exc)
    else:
        raise AssertionError("A mesma pesquisa não pode ser retomada duas vezes ao mesmo tempo")
