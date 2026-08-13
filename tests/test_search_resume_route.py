from datetime import datetime
from types import SimpleNamespace

from app.api.routes import searches


def test_resume_route_queues_background_processing_and_preserves_search_id(monkeypatch) -> None:
    search = SimpleNamespace(
        id="search-resume-test",
        status="PENDING",
        start_date=datetime(2026, 1, 1),
        end_date=datetime(2026, 1, 31),
        created_at=datetime(2026, 1, 1),
        updated_at=datetime(2026, 1, 2),
        total_sources=1,
        total_editions=2,
        total_results=1,
        progress_percentage=50,
        tasks=[],
    )

    class FakeService:
        def get_search(self, search_id: str):
            assert search_id == search.id
            return search

        def prepare_resume(self, search_id: str):
            assert search_id == search.id
            return search

        def get_search_sources(self, search_id: str):
            assert search_id == search.id
            return []

        def close(self):
            return None

    class FakeCoordinator:
        def __init__(self):
            self.submitted = []

        def is_running(self, search_id: str) -> bool:
            assert search_id == search.id
            return False

        def submit(self, search_id: str) -> bool:
            self.submitted.append(search_id)
            return True

    monkeypatch.setattr(searches, "SearchService", FakeService)
    coordinator = FakeCoordinator()
    monkeypatch.setattr(searches, "search_coordinator", coordinator)

    response = searches.resume_search(search.id)

    assert response["search_id"] == search.id
    assert response["status"] == "PENDING"
    assert "preservados" in str(response["message"])
    assert coordinator.submitted == [search.id]
