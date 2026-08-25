from app.adapters.registry import (
    category_allowed_for_scope,
    get_adapter,
    get_physical_source_id,
    get_registered_scope_codes,
    get_scope_info,
)
from app.search_engine.engine import DynamicSearchEngine


def test_registered_scopes_include_implemented_city_and_state_scopes() -> None:
    codes = set(get_registered_scope_codes())

    assert "PALMAS_PREF" in codes
    assert "PALMAS_PREV" in codes
    assert "TOCANTINS_SECAD" in codes
    assert "TOCANTINS_IGEPREV" in codes
    assert "ARAGUAINA_PREF" in codes
    assert "ARAGUAINA_PREV" in codes
    assert "GURUPI_PREF" in codes
    assert "GURUPI_PREV" in codes
    assert {
        "CARIRI_PREF",
        "CARIRI_PREV",
        "SAO_JOSE_DOS_CAMPOS_PREF",
        "SAO_JOSE_DOS_CAMPOS_PREV",
        "FORMOSO_DO_ARAGUAIA_PREF",
        "FORMOSO_DO_ARAGUAIA_PREV",
        "ARIQUEMES_PREF",
        "ARIQUEMES_PREV",
        "GUARAI_PREF",
        "GUARAI_PREV",
    }.issubset(codes)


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


def test_araguaina_scopes_share_same_physical_diary() -> None:
    assert get_physical_source_id("ARAGUAINA_PREF") == "ARAGUAINA_DIARIO"
    assert get_physical_source_id("ARAGUAINA_PREV") == "ARAGUAINA_DIARIO"

    pref = get_scope_info("ARAGUAINA_PREF")
    prev = get_scope_info("ARAGUAINA_PREV")
    assert pref["physical_source_id"] == "ARAGUAINA_DIARIO"
    assert prev["physical_source_id"] == "ARAGUAINA_DIARIO"


def test_gurupi_scopes_share_same_physical_diary() -> None:
    assert get_physical_source_id("GURUPI_PREF") == "GURUPI_DIARIO"
    assert get_physical_source_id("GURUPI_PREV") == "GURUPI_DIARIO"

    pref = get_scope_info("GURUPI_PREF")
    prev = get_scope_info("GURUPI_PREV")
    assert pref["physical_source_id"] == "GURUPI_DIARIO"
    assert prev["physical_source_id"] == "GURUPI_DIARIO"


def test_new_city_scopes_share_one_physical_diary_per_city() -> None:
    pairs = {
        "CARIRI": ("CARIRI_PREF", "CARIRI_PREV", "CARIRI_DIARIO"),
        "SJC": (
            "SAO_JOSE_DOS_CAMPOS_PREF",
            "SAO_JOSE_DOS_CAMPOS_PREV",
            "SAO_JOSE_DOS_CAMPOS_DIARIO",
        ),
        "FORMOSO": (
            "FORMOSO_DO_ARAGUAIA_PREF",
            "FORMOSO_DO_ARAGUAIA_PREV",
            "FORMOSO_DO_ARAGUAIA_DIARIO",
        ),
        "ARIQUEMES": ("ARIQUEMES_PREF", "ARIQUEMES_PREV", "ARIQUEMES_DIARIO"),
        "GUARAI": ("GUARAI_PREF", "GUARAI_PREV", "GUARAI_DIARIO"),
    }

    for pref, prev, physical in pairs.values():
        assert get_physical_source_id(pref) == physical
        assert get_physical_source_id(prev) == physical


def test_get_adapter_returns_correct_physical_diary_adapter() -> None:
    palmas_adapter = get_adapter("PALMAS_PREF")
    tocantins_adapter = get_adapter("TOCANTINS_SECAD")
    araguaina_adapter = get_adapter("ARAGUAINA_PREF")
    gurupi_adapter = get_adapter("GURUPI_PREF")

    assert palmas_adapter.get_source_info()["id"] == "PALMAS_DIARIO"
    assert palmas_adapter.get_source_info()["adapter_name"] == "PalmasAdapter"
    assert tocantins_adapter.get_source_info()["id"] == "TOCANTINS_DOE"
    assert tocantins_adapter.get_source_info()["adapter_name"] == "TocantinsDOEAdapter"
    assert araguaina_adapter.get_source_info()["id"] == "ARAGUAINA_DIARIO"
    assert araguaina_adapter.get_source_info()["adapter_name"] == "AraguainaDiarioAdapter"
    assert gurupi_adapter.get_source_info()["adapter_name"] == "GurupiDiarioAdapter"
    assert all(
        isinstance(adapter, DynamicSearchEngine)
        for adapter in (palmas_adapter, tocantins_adapter, araguaina_adapter, gurupi_adapter)
    )
    assert {adapter.get_source_info()["behavior"] for adapter in (palmas_adapter, tocantins_adapter)} == {"generic"}
    assert araguaina_adapter.get_source_info()["behavior"] == "araguaina_api"
    assert gurupi_adapter.get_source_info()["behavior"] == "gurupi_portal"

    new_behaviors = {
        "CARIRI_PREF": "nucleogov_api",
        "FORMOSO_DO_ARAGUAIA_PREF": "nucleogov_api",
        "SAO_JOSE_DOS_CAMPOS_PREF": "sjc_portal",
        "GUARAI_PREF": "wordpress_diary",
        "ARIQUEMES_PREF": "sigpub_portal",
    }
    for code, behavior in new_behaviors.items():
        adapter = get_adapter(code)
        assert isinstance(adapter, DynamicSearchEngine)
        assert adapter.get_source_info()["behavior"] == behavior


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

    assert category_allowed_for_scope("ARAGUAINA_PREF", "EXONERATION") is True
    assert category_allowed_for_scope("ARAGUAINA_PREF", "RETIREMENT") is False
    assert category_allowed_for_scope("ARAGUAINA_PREV", "RETIREMENT") is True
    assert category_allowed_for_scope("ARAGUAINA_PREV", "PENSION") is True
    assert category_allowed_for_scope("ARAGUAINA_PREV", "EXONERATION") is False

    assert category_allowed_for_scope("GURUPI_PREF", "EXONERATION") is True
    assert category_allowed_for_scope("GURUPI_PREF", "RETIREMENT") is False
    assert category_allowed_for_scope("GURUPI_PREV", "RETIREMENT") is True
    assert category_allowed_for_scope("GURUPI_PREV", "PENSION") is True
    assert category_allowed_for_scope("GURUPI_PREV", "EXONERATION") is False
