import pytest

from app.services.coverage_service import (
    build_coverage_summary,
    get_coverage_catalog,
    resolve_requested_sources,
)


def test_unknown_convenio_uses_only_enabled_supported_scopes() -> None:
    sources, mode = resolve_requested_sources(
        unknown_convenio=True,
        sources=None,
        enabled_codes=["PALMAS_PREF", "PALMAS_PREV"],
    )

    assert sources == ["PALMAS_PREF", "PALMAS_PREV"]
    assert mode == "UNKNOWN_CONVENIO"


def test_unknown_convenio_rejects_explicit_sources_to_avoid_ambiguity() -> None:
    with pytest.raises(ValueError, match="unknown_convenio=true"):
        resolve_requested_sources(
            unknown_convenio=True,
            sources=["PALMAS_PREF"],
            enabled_codes=["PALMAS_PREF", "PALMAS_PREV"],
        )


def test_known_convenio_requires_explicit_source() -> None:
    with pytest.raises(ValueError, match="Informe pelo menos um convênio"):
        resolve_requested_sources(
            unknown_convenio=False,
            sources=None,
            enabled_codes=["PALMAS_PREF", "GURUPI_PREF"],
        )


def test_known_convenio_uses_only_selected_source() -> None:
    sources, mode = resolve_requested_sources(
        unknown_convenio=False,
        sources=["GURUPI_PREF"],
        enabled_codes=["PALMAS_PREF", "GURUPI_PREF"],
    )

    assert sources == ["GURUPI_PREF"]
    assert mode == "SELECTED_CONVENIOS"


def test_disabled_convenio_is_rejected_even_when_in_catalog() -> None:
    with pytest.raises(ValueError, match="não está habilitado"):
        resolve_requested_sources(
            unknown_convenio=False,
            sources=["GURUPI_PREF"],
            enabled_codes=["PALMAS_PREF"],
        )


def test_outside_authorized_coverage_is_rejected() -> None:
    with pytest.raises(ValueError, match="fora da cobertura"):
        resolve_requested_sources(
            unknown_convenio=False,
            sources=["CONVENIO_NAO_AUTORIZADO"],
            enabled_codes=["PALMAS_PREF", "PALMAS_PREV"],
        )


def test_catalog_distinguishes_enabled_and_implemented_disabled() -> None:
    catalog = get_coverage_catalog(
        enabled_codes=["PALMAS_PREF", "PALMAS_PREV"]
    )
    by_code = {str(item["code"]): item for item in catalog}

    assert by_code["PALMAS_PREF"]["implementation_status"] == "ENABLED"
    assert by_code["PALMAS_PREV"]["implementation_status"] == "ENABLED"
    assert by_code["TOCANTINS_SECAD"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["TOCANTINS_IGEPREV"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["ARAGUAINA_PREF"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["ARAGUAINA_PREV"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["GURUPI_PREF"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["GURUPI_PREV"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["CARIRI_PREF"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["SAO_JOSE_DOS_CAMPOS_PREF"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["FORMOSO_DO_ARAGUAIA_PREF"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["ARIQUEMES_PREF"]["implementation_status"] == "IMPLEMENTED_DISABLED"
    assert by_code["GUARAI_PREF"]["implementation_status"] == "IMPLEMENTED_DISABLED"


def test_coverage_summary_never_claims_unsearched_scopes_were_negative() -> None:
    summary = build_coverage_summary(
        start_date="2026-01-01",
        end_date="2026-08-11",
        searched_sources=["PALMAS_PREF", "PALMAS_PREV"],
        mode="SELECTED_CONVENIOS",
        enabled_codes=[
            "PALMAS_PREF",
            "PALMAS_PREV",
            "TOCANTINS_SECAD",
            "TOCANTINS_IGEPREV",
        ],
    )

    assert summary["searched_convenios"] == ["PALMAS_PREF", "PALMAS_PREV"]
    assert "TOCANTINS_SECAD" in summary["enabled_but_not_searched"]
    assert "TOCANTINS_IGEPREV" in summary["enabled_but_not_searched"]
    assert "ARAGUAINA_PREF" in summary["implemented_but_disabled"]
    assert "ARAGUAINA_PREV" in summary["implemented_but_disabled"]
    assert "GURUPI_PREF" in summary["implemented_but_disabled"]
    assert "GURUPI_PREV" in summary["implemented_but_disabled"]
    assert "GURUPI_PREV" not in summary["not_implemented_yet"]
    assert "CARIRI_PREF" in summary["implemented_but_disabled"]
    assert summary["not_implemented_yet"] == []
    assert "ARAGUAINA_PREF" not in summary["not_implemented_yet"]
    assert "TOCANTINS_SECAD" not in summary["not_implemented_yet"]
    assert "TOCANTINS_IGEPREV" not in summary["not_implemented_yet"]
    assert summary["period"] == {
        "start_date": "2026-01-01",
        "end_date": "2026-08-11",
    }


def test_coverage_summary_lists_implemented_disabled_when_environment_disables_them() -> None:
    summary = build_coverage_summary(
        start_date="2026-01-01",
        end_date="2026-01-31",
        searched_sources=["PALMAS_PREF", "PALMAS_PREV"],
        mode="UNKNOWN_CONVENIO",
        enabled_codes=["PALMAS_PREF", "PALMAS_PREV"],
    )

    assert summary["enabled_but_not_searched"] == []
    assert "TOCANTINS_SECAD" in summary["implemented_but_disabled"]
    assert "TOCANTINS_IGEPREV" in summary["implemented_but_disabled"]
    assert "ARAGUAINA_PREF" in summary["implemented_but_disabled"]
    assert "ARAGUAINA_PREV" in summary["implemented_but_disabled"]
    assert "GURUPI_PREF" in summary["implemented_but_disabled"]
    assert "GURUPI_PREV" in summary["implemented_but_disabled"]
    assert "GURUPI_PREV" not in summary["not_implemented_yet"]
