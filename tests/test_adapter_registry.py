from app.adapters.registry import get_adapter, list_sources


def test_list_sources_returns_palmas_adapter_info() -> None:
    sources = list_sources()

    assert len(sources) == 1
    assert sources[0]["code"] == "PALMAS_PREF"
    assert sources[0]["name"] == "Prefeitura de Palmas"


def test_get_adapter_returns_palmas_adapter() -> None:
    adapter = get_adapter("PALMAS_PREF")
    source_info = adapter.get_source_info()

    assert source_info["id"] == "PALMAS_PREF"
    assert source_info["adapter_name"] == "PalmasAdapter"
