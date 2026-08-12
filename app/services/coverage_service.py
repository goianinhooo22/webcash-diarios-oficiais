from __future__ import annotations

from datetime import date, datetime
from typing import Iterable

from app.adapters.registry import get_enabled_adapter_codes, get_registered_scope_codes


TARGET_SCOPE_CATALOG: tuple[dict[str, str], ...] = (
    {"code": "ARAGUAINA_PREF", "name": "Araguaína - Prefeitura", "group": "Araguaína", "entity_type": "PREF"},
    {"code": "ARAGUAINA_PREV", "name": "Araguaína - Previdência", "group": "Araguaína", "entity_type": "PREV"},
    {"code": "PALMAS_PREF", "name": "Palmas - Prefeitura", "group": "Palmas", "entity_type": "PREF"},
    {"code": "PALMAS_PREV", "name": "Palmas - PREVIPALMAS", "group": "Palmas", "entity_type": "PREV"},
    {"code": "TOCANTINS_SECAD", "name": "Estado do Tocantins - SECAD", "group": "Estado do Tocantins", "entity_type": "STATE_ADMIN"},
    {"code": "TOCANTINS_IGEPREV", "name": "Estado do Tocantins - IGEPREV", "group": "Estado do Tocantins", "entity_type": "STATE_PREV"},
    {"code": "GURUPI_PREF", "name": "Gurupi - Prefeitura", "group": "Gurupi", "entity_type": "PREF"},
    {"code": "GURUPI_PREV", "name": "Gurupi - Gurupi Prev", "group": "Gurupi", "entity_type": "PREV"},
    {"code": "CARIRI_PREF", "name": "Cariri - Prefeitura", "group": "Cariri", "entity_type": "PREF"},
    {"code": "CARIRI_PREV", "name": "Cariri - Previdência", "group": "Cariri", "entity_type": "PREV"},
    {"code": "SAO_JOSE_DOS_CAMPOS_PREF", "name": "São José dos Campos - Prefeitura", "group": "São José dos Campos", "entity_type": "PREF"},
    {"code": "SAO_JOSE_DOS_CAMPOS_PREV", "name": "São José dos Campos - Previdência", "group": "São José dos Campos", "entity_type": "PREV"},
    {"code": "FORMOSO_DO_ARAGUAIA_PREF", "name": "Formoso do Araguaia - Prefeitura", "group": "Formoso do Araguaia", "entity_type": "PREF"},
    {"code": "FORMOSO_DO_ARAGUAIA_PREV", "name": "Formoso do Araguaia - Previdência", "group": "Formoso do Araguaia", "entity_type": "PREV"},
    {"code": "ARIQUEMES_PREF", "name": "Ariquemes - Prefeitura", "group": "Ariquemes", "entity_type": "PREF"},
    {"code": "ARIQUEMES_PREV", "name": "Ariquemes - Previdência", "group": "Ariquemes", "entity_type": "PREV"},
    {"code": "GUARAI_PREF", "name": "Guaraí - Prefeitura", "group": "Guaraí", "entity_type": "PREF"},
    {"code": "GUARAI_PREV", "name": "Guaraí - Previdência", "group": "Guaraí", "entity_type": "PREV"},
)

TARGET_SCOPE_CODES = frozenset(item["code"] for item in TARGET_SCOPE_CATALOG)


def get_coverage_catalog(
    *,
    enabled_codes: Iterable[str] | None = None,
) -> list[dict[str, object]]:
    registered = set(get_registered_scope_codes())
    enabled = set(enabled_codes) if enabled_codes is not None else set(get_enabled_adapter_codes())
    catalog: list[dict[str, object]] = []

    for item in TARGET_SCOPE_CATALOG:
        code = item["code"]
        if code in enabled:
            implementation_status = "ENABLED"
        elif code in registered:
            implementation_status = "IMPLEMENTED_DISABLED"
        else:
            implementation_status = "PLANNED"

        catalog.append(
            {
                **item,
                "implementation_status": implementation_status,
                "searchable_now": code in enabled,
            }
        )
    return catalog


def resolve_requested_sources(
    *,
    unknown_convenio: bool,
    sources: list[str] | None,
    enabled_codes: Iterable[str] | None = None,
) -> tuple[list[str], str]:
    enabled = list(enabled_codes) if enabled_codes is not None else get_enabled_adapter_codes()
    enabled_target_codes = [code for code in enabled if code in TARGET_SCOPE_CODES]

    requested = [str(source).strip() for source in (sources or []) if str(source).strip()]
    outside_catalog = [source for source in requested if source not in TARGET_SCOPE_CODES]
    if outside_catalog:
        raise ValueError(
            "Convênio fora da cobertura autorizada: " + ", ".join(outside_catalog)
        )

    disabled_requested = [source for source in requested if source not in enabled_target_codes]
    if disabled_requested:
        raise ValueError(
            "Convênio não está habilitado para pesquisa: " + ", ".join(disabled_requested)
        )

    if unknown_convenio and requested:
        raise ValueError(
            "Quando unknown_convenio=true, não envie sources. "
            "O sistema seleciona automaticamente todos os convênios implementados e habilitados."
        )

    if unknown_convenio:
        if not enabled_target_codes:
            raise ValueError("Nenhum convênio da cobertura autorizada está habilitado para pesquisa.")
        return enabled_target_codes, "UNKNOWN_CONVENIO"

    if requested:
        return requested, "SELECTED_CONVENIOS"

    raise ValueError(
        "Informe pelo menos um convênio em sources ou use unknown_convenio=true quando o convênio for desconhecido."
    )


def build_coverage_summary(
    *,
    start_date: date | datetime | str,
    end_date: date | datetime | str,
    searched_sources: Iterable[str],
    mode: str,
    enabled_codes: Iterable[str] | None = None,
) -> dict[str, object]:
    sources = list(dict.fromkeys(str(source) for source in searched_sources))
    searched_set = set(sources)
    catalog = get_coverage_catalog(enabled_codes=enabled_codes)

    enabled_not_searched = [
        item["code"]
        for item in catalog
        if item["implementation_status"] == "ENABLED" and item["code"] not in searched_set
    ]
    implemented_disabled = [
        item["code"]
        for item in catalog
        if item["implementation_status"] == "IMPLEMENTED_DISABLED"
    ]
    planned = [
        item["code"]
        for item in catalog
        if item["implementation_status"] == "PLANNED"
    ]

    return {
        "mode": mode,
        "period": {
            "start_date": _date_value(start_date),
            "end_date": _date_value(end_date),
        },
        "searched_convenios": sources,
        "searched_count": len(sources),
        "coverage_limit": [item["code"] for item in TARGET_SCOPE_CATALOG],
        "enabled_but_not_searched": enabled_not_searched,
        "implemented_but_disabled": implemented_disabled,
        "not_implemented_yet": planned,
        "notice": (
            "A pesquisa é limitada aos convênios definidos pela WebCash. Somente os códigos em "
            "searched_convenios foram consultados nesta execução. ENABLED que não estejam nessa "
            "lista aparecem em enabled_but_not_searched. IMPLEMENTED_DISABLED já existem no "
            "sistema, mas estão desligados. PLANNED ainda não foram implementados. Nenhum escopo "
            "não pesquisado pode ser tratado como resultado negativo."
        ),
    }


def _date_value(value: date | datetime | str) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)
