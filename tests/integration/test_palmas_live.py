import pytest

from app.adapters.palmas.diario import PalmasAdapter


@pytest.mark.integration
def test_palmas_live_adapter_can_connect_and_search() -> None:
    adapter = PalmasAdapter()
    if not adapter.validate_connection():
        pytest.skip("Palmas portal not reachable from this environment")

    results = adapter.search_remote("aposentadoria", "01/01/2026", "31/07/2026")
    assert isinstance(results, list)
