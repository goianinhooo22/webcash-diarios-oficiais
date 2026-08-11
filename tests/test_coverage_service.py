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


def test_outside_authorized_coverage_is_rejected() -> None:
    with pytest.raises(ValueError, match="fora da cobertura"):
        resolve_requested_sources(
            unknown_convenio=False,
            sources=["CONVENIO_NAO_AUTORIZADO"],
            enabled_codes=["PALMAS_PREF", "PALMAS_PREV"],
        )


def test_catalog_distinguishes_enabled_implemented_disabled_and_planned() -> None:
    catalog = get_coverage_catalog()
    by_code = {str(item["code"]): item for item in catalog}

    assert by_code["PALMAS_PREF"]["implementation_status"] in {"ENABLED", "IMPLEMENTED_DISABLED"}
    assert by_code["PALMAS_PREV"]["implementation_status"] in {"ENABLED", "IMPLEMENTED_DISABLED"}
    assert by_code["TOCANTINS_SECAD"]["implementation_status"] in {"ENABLED", "IMPLEMENTED_DISABLED"}
    assert by_code["TOCANTINS_IGEPREV"]["implementation_status"] in {"ENABLED", "IMPLEMENTED_DISABLED"}
    assert by_code["ARAGUAINA_PREF"]["implementation_status"] == "PLANNED"


def test_coverage_summary_never_claims_unsearched_scopes_were_negative() -> None:
    summary = build_coverage_summary(
        start_date="2026-01-01",
        end_date="2026-08-11",
        searched_sources=["PALMAS_PREF", "PALMAS_PREV"],
        mode="UNKNOWN_CONVENIO",
    )

    assert summary["searched_convenios"] == ["PALMAS_PREF", "PALMAS_PREV"]
    assert "TOCANTINS_SECAD" in summary["implemented_but_disabled"]
    assert "TOCANTINS_IGEPREV" in summary["implemented_but_disabled"]
    assert "ARAGUAINA_PREF" in summary["not_implemented_yet"]
    assert "TOCANTINS_SECAD" not in summary["not_implemented_yet"]
    assert "TOCANTINS_IGEPREV" not in summary["not_implemented_yet"]
    assert summary["period"] == {
        "start_date": "2026-01-01",
        "end_date": "2026-08-11",
    }
