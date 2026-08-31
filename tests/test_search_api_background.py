from datetime import date, datetime
from types import SimpleNamespace

from app.api.routes.searches import (
    MonthlyRetirementSearchRequest,
    SearchCreateRequest,
    create_monthly_retirement_search,
    create_search,
)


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


def test_monthly_retirement_search_schedules_exactly_one_selected_source(monkeypatch) -> None:
    search = SimpleNamespace(
        id="search-retirements-test",
        search_type="MONTHLY_RETIREMENT",
        status="PENDING",
        start_date=datetime(2026, 2, 1),
        end_date=datetime(2026, 2, 28),
        created_at=datetime(2026, 2, 1),
        updated_at=datetime(2026, 2, 1),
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

        def create_monthly_retirement_search(self, month, source_code, run_processing=False):
            assert month == "2026-02"
            assert source_code == "PALMAS_PREF"
            assert run_processing is False
            return search

        def get_search_sources(self, search_id):
            assert search_id == search.id
            return [
                SimpleNamespace(
                    source_id="PALMAS_PREF",
                    selected=True,
                    status="PENDING",
                    error_type=None,
                    error_message=None,
                    processed_at=None,
                )
            ]

    monkeypatch.setattr("app.api.routes.searches.SearchService", FakeService)
    background = FakeBackgroundTasks()

    response = create_monthly_retirement_search(
        MonthlyRetirementSearchRequest(month="2026-02", source="PALMAS_PREF"),
        background,
    )

    assert response["search_type"] == "MONTHLY_RETIREMENT"
    assert [item["source_id"] for item in response["sources"]] == ["PALMAS_PREF"]
    assert len(background.tasks) == 1
    _, args, kwargs = background.tasks[0]
    assert args == (search.id,)
    assert kwargs == {}
