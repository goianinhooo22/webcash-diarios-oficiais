from pathlib import Path
from types import SimpleNamespace

from app.services.version_history import synchronize_history_version


class FakeRepository:
    def __init__(self, searches: list[object]) -> None:
        self.searches = list(searches)
        self.recovered = 0
        self.deleted = 0

    def list_searches(self) -> list[object]:
        return list(self.searches)

    def recover_interrupted_searches(self) -> int:
        self.recovered += 1
        return 0

    def delete_searches(self) -> list[str]:
        deleted_ids = [str(search.id) for search in self.searches]
        self.searches = []
        self.deleted += len(deleted_ids)
        return deleted_ids


def test_existing_history_is_cleared_when_version_tracking_is_introduced(
    tmp_path: Path,
) -> None:
    repository = FakeRepository([SimpleNamespace(id="search-old")])
    marker = tmp_path / "app-version.json"

    result = synchronize_history_version(
        repository,
        current_version="0.3.0-beta",
        marker_path=marker,
    )

    assert result["history_cleared"] is True
    assert result["deleted_searches"] == 1
    assert repository.searches == []
    assert marker.is_file()


def test_same_version_preserves_new_search_history(tmp_path: Path) -> None:
    repository = FakeRepository([])
    marker = tmp_path / "app-version.json"
    synchronize_history_version(
        repository,
        current_version="0.3.0-beta",
        marker_path=marker,
    )
    repository.searches.append(SimpleNamespace(id="search-new"))

    result = synchronize_history_version(
        repository,
        current_version="0.3.0-beta",
        marker_path=marker,
    )

    assert result["history_cleared"] is False
    assert [search.id for search in repository.searches] == ["search-new"]


def test_new_version_clears_history_but_not_external_index_state(tmp_path: Path) -> None:
    repository = FakeRepository([])
    marker = tmp_path / "app-version.json"
    synchronize_history_version(
        repository,
        current_version="0.3.0-beta",
        marker_path=marker,
    )
    repository.searches.append(SimpleNamespace(id="search-before-update"))

    result = synchronize_history_version(
        repository,
        current_version="0.3.1-beta",
        marker_path=marker,
    )

    assert result["previous_version"] == "0.3.0-beta"
    assert result["history_cleared"] is True
    assert result["deleted_searches"] == 1
