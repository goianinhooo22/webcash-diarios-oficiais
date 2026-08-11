from app.adapters.registry import (
    category_allowed_for_scope,
    get_adapter,
    get_physical_source_id,
    get_registered_scope_codes,
    get_scope_info,
)


def test_registered_scopes_include_palmas_and_tocantins_scopes() -> None:
    codes = set(get_registered_scope_codes())

    assert "PALMAS_PREF" in codes
    assert "PALMAS_PREV" in codes
    assert "TOCANTINS_SECAD" in codes
    assert "TOCANTINS_IGEPREV" in codes


def test_palmas_scopes_share_same_physical_diary() -> None:
    assert get_physical_source_id("PALMAS_PREF") == "PALMAS_DIARIO"
    assert get_physical_source_id("PALMAS_PREV") == "PALMAS_DIARIO"

    pref = get_scope_info("PALMAS_PREF")
    prev = get_scope_info("PALMAS_PREV")
    assert pref["physical_source_id"] == "PALMAS_DIARIO"
    assert prev["physical_source_id"] == "PALMAS_DIARIO"


def test_tocantins_scopes_share_same_physical_doe() -> None:
    assert get_physical_source_id("TOCANTINS_SECAD") == "TOCANTINS_DOE"
    assert get_physical_source_id("TOCANTINS_IGEPREV") == "TOCANTINS_DOE"

    secad = get_scope_info("TOCANTINS_SECAD")
    igeprev = get_scope_info("TOCANTINS_IGEPREV")
    assert secad["physical_source_id"] == "TOCANTINS_DOE"
    assert igeprev["physical_source_id"] == "TOCANTINS_DOE"


def test_get_adapter_returns_correct_physical_diary_adapter() -> None:
    palmas_adapter = get_adapter("PALMAS_PREF")
    tocantins_adapter = get_adapter("TOCANTINS_SECAD")

    assert palmas_adapter.get_source_info()["id"] == "PALMAS_DIARIO"
    assert palmas_adapter.get_source_info()["adapter_name"] == "PalmasAdapter"
    assert tocantins_adapter.get_source_info()["id"] == "TOCANTINS_DOE"
    assert tocantins_adapter.get_source_info()["adapter_name"] == "TocantinsDOEAdapter"


def test_scope_category_filter_separates_functional_and_previdenciary_events() -> None:
    assert category_allowed_for_scope("PALMAS_PREF", "EXONERATION") is True
    assert category_allowed_for_scope("PALMAS_PREF", "RETIREMENT") is False
    assert category_allowed_for_scope("PALMAS_PREV", "RETIREMENT") is True
    assert category_allowed_for_scope("PALMAS_PREV", "PENSION") is True
    assert category_allowed_for_scope("PALMAS_PREV", "EXONERATION") is False

    assert category_allowed_for_scope("TOCANTINS_SECAD", "EXONERATION") is True
    assert category_allowed_for_scope("TOCANTINS_SECAD", "RETIREMENT") is False
    assert category_allowed_for_scope("TOCANTINS_IGEPREV", "RETIREMENT") is True
    assert category_allowed_for_scope("TOCANTINS_IGEPREV", "PENSION") is True
    assert category_allowed_for_scope("TOCANTINS_IGEPREV", "EXONERATION") is False
