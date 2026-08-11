from app.adapters.registry import (
    category_allowed_for_scope,
    get_adapter,
    get_physical_source_id,
    get_scope_info,
    list_sources,
)


def test_list_sources_returns_palmas_pref_and_prev_scopes() -> None:
    sources = list_sources()
    codes = {str(source["code"]) for source in sources}

    assert "PALMAS_PREF" in codes
    assert "PALMAS_PREV" in codes


def test_palmas_scopes_share_same_physical_diary() -> None:
    assert get_physical_source_id("PALMAS_PREF") == "PALMAS_DIARIO"
    assert get_physical_source_id("PALMAS_PREV") == "PALMAS_DIARIO"

    pref = get_scope_info("PALMAS_PREF")
    prev = get_scope_info("PALMAS_PREV")
    assert pref["physical_source_id"] == "PALMAS_DIARIO"
    assert prev["physical_source_id"] == "PALMAS_DIARIO"


def test_get_adapter_returns_physical_palmas_diary_adapter() -> None:
    adapter = get_adapter("PALMAS_PREF")
    source_info = adapter.get_source_info()

    assert source_info["id"] == "PALMAS_DIARIO"
    assert source_info["adapter_name"] == "PalmasAdapter"


def test_scope_category_filter_separates_functional_and_previdenciary_events() -> None:
    assert category_allowed_for_scope("PALMAS_PREF", "EXONERATION") is True
    assert category_allowed_for_scope("PALMAS_PREF", "RETIREMENT") is False
    assert category_allowed_for_scope("PALMAS_PREV", "RETIREMENT") is True
    assert category_allowed_for_scope("PALMAS_PREV", "PENSION") is True
    assert category_allowed_for_scope("PALMAS_PREV", "EXONERATION") is False
