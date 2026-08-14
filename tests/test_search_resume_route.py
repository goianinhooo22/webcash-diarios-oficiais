from datetime import datetime
from types import SimpleNamespace

from app.api.routes import searches


def test_running_search_explains_current_name_and_edition() -> None:
    search = SimpleNamespace(
        id="search-progress-test",
        status="RUNNING",
        total_sources=1,
        total_editions=14,
        total_results=2,
        progress_percentage=16,
        tasks=[
            SimpleNamespace(status="COMPLETED", total_candidates=2, processed_candidates=2),
            SimpleNamespace(status="RUNNING", total_candidates=14, processed_candidates=4),
            SimpleNamespace(status="PENDING", total_candidates=0, processed_candidates=0),
        ],
    )

    response = searches._serialize_search(search)

    assert response["completed_tasks"] == 1
    assert response["total_tasks"] == 3
    assert response["progress_detail"] == "Analisando nome 2 de 3 · edição 5 de 14"


def test_running_search_explains_full_previdenciary_verification() -> None:
    search = SimpleNamespace(
        id="search-verification-test",
        status="RUNNING",
        total_sources=1,
        total_editions=111,
        total_results=0,
        progress_percentage=97,
        tasks=[
            SimpleNamespace(status="COMPLETED", total_candidates=2, processed_candidates=2),
            SimpleNamespace(status="RUNNING", total_candidates=111, processed_candidates=40),
        ],
    )

    response = searches._serialize_search(search)

    assert response["progress_detail"] == (
        "Conferindo casos sem conclusão em todas as edições oficiais · "
        "edição 41 de 111"
    )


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
