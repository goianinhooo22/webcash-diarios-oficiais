from fastapi import HTTPException

from app.api.routes import searches


class FakeService:
    deleted_requests: list[list[str] | None] = []
    failure: ValueError | None = None

    def delete_searches(self, search_ids: list[str] | None = None) -> list[str]:
        self.deleted_requests.append(search_ids)
        if self.failure is not None:
            raise self.failure
        return ["search-1", "search-2"] if search_ids is None else list(search_ids)

    def close(self) -> None:
        return None


def test_batch_delete_route_deletes_selected_searches(monkeypatch) -> None:
    FakeService.deleted_requests = []
    FakeService.failure = None
    monkeypatch.setattr(searches, "SearchService", FakeService)

    response = searches.delete_searches(
        searches.SearchDeleteRequest(search_ids=["search-1", "search-2", "search-1"])
    )

    assert response["deleted_count"] == 2
    assert response["deleted_search_ids"] == ["search-1", "search-2"]
    assert FakeService.deleted_requests == [["search-1", "search-2"]]


def test_batch_delete_route_can_delete_all_history(monkeypatch) -> None:
    FakeService.deleted_requests = []
    FakeService.failure = None
    monkeypatch.setattr(searches, "SearchService", FakeService)

    response = searches.delete_searches(
        searches.SearchDeleteRequest(delete_all=True)
    )

    assert response["deleted_count"] == 2
    assert FakeService.deleted_requests == [None]


def test_batch_delete_route_reports_active_search_conflict(monkeypatch) -> None:
    FakeService.deleted_requests = []
    FakeService.failure = ValueError("Interrompa as pesquisas em andamento")
    monkeypatch.setattr(searches, "SearchService", FakeService)

    try:
        searches.delete_searches(searches.SearchDeleteRequest(delete_all=True))
    except HTTPException as exc:
        assert exc.status_code == 409
        assert "andamento" in str(exc.detail)
    else:
        raise AssertionError("A rota deve proteger pesquisas em andamento")
