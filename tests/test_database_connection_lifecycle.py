from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import QueuePool

from app.api.routes.searches import get_search_results, list_searches
from app.database.models import Base
from app.database.models.search import Search
from app.workers.search_worker import SearchWorker


def test_repeated_result_polling_returns_every_connection_to_the_pool(tmp_path, monkeypatch) -> None:
    database_path = tmp_path / "polling.db"
    engine = create_engine(
        f"sqlite:///{database_path.as_posix()}",
        poolclass=QueuePool,
        pool_size=1,
        max_overflow=0,
        pool_timeout=0.1,
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    test_session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with test_session() as session:
        session.add(
            Search(
                id="search-pool-regression",
                start_date=datetime(2026, 8, 1),
                end_date=datetime(2026, 8, 2),
                created_at=datetime(2026, 8, 28),
                updated_at=datetime(2026, 8, 28),
                status="RUNNING",
                total_sources=0,
                total_editions=0,
                total_results=0,
                progress_percentage=50,
            )
        )
        session.commit()

    monkeypatch.setattr(
        "app.database.repositories.search_repository.SessionLocal",
        test_session,
    )

    try:
        for _ in range(30):
            response = get_search_results("search-pool-regression")
            assert response["search"]["status"] == "RUNNING"
            assert response["results"] == []
            assert engine.pool.checkedout() == 0

        assert len(list_searches()) == 1
        assert engine.pool.checkedout() == 0
    finally:
        engine.dispose()


def test_background_worker_closes_its_service(monkeypatch) -> None:
    events: list[str] = []

    class FakeService:
        def __enter__(self):
            events.append("open")
            return self

        def __exit__(self, exc_type, exc, traceback):
            events.append("close")

        def process_search(self, search_id: str) -> None:
            assert search_id == "search-worker"
            events.append("process")

    monkeypatch.setattr("app.workers.search_worker.SearchService", FakeService)

    SearchWorker().run("search-worker")

    assert events == ["open", "process", "close"]
