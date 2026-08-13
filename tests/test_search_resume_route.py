from datetime import datetime
from types import SimpleNamespace

from fastapi import BackgroundTasks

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

    monkeypatch.setattr(searches, "SearchService", FakeService)
    background_tasks = BackgroundTasks()

    response = searches.resume_search(search.id, background_tasks)

    assert response["search_id"] == search.id
    assert response["status"] == "PENDING"
    assert "preservados" in str(response["message"])
    assert len(background_tasks.tasks) == 1
