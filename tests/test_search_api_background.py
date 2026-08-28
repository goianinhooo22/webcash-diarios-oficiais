from datetime import date, datetime
from types import SimpleNamespace

from app.api.routes.searches import SearchCreateRequest, create_search


class FakeBackgroundTasks:
    def __init__(self) -> None:
        self.tasks = []

    def add_task(self, function, *args, **kwargs) -> None:
        self.tasks.append((function, args, kwargs))


def test_create_search_returns_pending_and_schedules_existing_id(monkeypatch) -> None:
    search = SimpleNamespace(
        id="search-background-test",
        status="PENDING",
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 2),
        created_at=datetime(2026, 1, 1),
        updated_at=datetime(2026, 1, 1),
        total_sources=1,
        total_editions=0,
        total_results=0,
        progress_percentage=0,
    )

    class FakeService:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return None

        def create_search(self, payload, run_processing=False):
            assert run_processing is False
            return search

        def get_search_sources(self, search_id):
            assert search_id == search.id
            return []

    monkeypatch.setattr("app.api.routes.searches.SearchService", FakeService)
    background = FakeBackgroundTasks()
    payload = SearchCreateRequest(
        names=["Maria Teste"],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 2),
        sources=["PALMAS_PREF"],
    )

    response = create_search(payload, background)

    assert response["search_id"] == search.id
    assert response["status"] == "PENDING"
    assert len(background.tasks) == 1
    _, args, kwargs = background.tasks[0]
    assert args == (search.id,)
    assert kwargs == {}
