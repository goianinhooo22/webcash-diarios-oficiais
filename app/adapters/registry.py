from __future__ import annotations

from dataclasses import dataclass
from typing import Type

from app.adapters.base import BaseDiarioAdapter
from app.adapters.palmas.diario import PalmasAdapter
from app.adapters.tocantins.diario import TocantinsDOEAdapter
from app.core.config import settings


@dataclass(frozen=True)
class SearchScope:
    code: str
    name: str
    entity_type: str
    physical_source_id: str
    adapter_class: Type[BaseDiarioAdapter]
    relevant_categories: frozenset[str]


FUNCTIONAL_CATEGORIES = frozenset(
    {
        "EXONERATION",
        "DISMISSAL",
        "SEPARATION",
        "VACANCY",
        "RELEVANT_LEAVE",
        "MUNICIPAL_TO_STATE",
        "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT",
    }
)

PREVIDENCIARY_CATEGORIES = frozenset({"RETIREMENT", "PENSION"})


SEARCH_SCOPES: dict[str, SearchScope] = {
    "PALMAS_PREF": SearchScope(
        code="PALMAS_PREF",
        name="Prefeitura de Palmas",
        entity_type="PREF",
        physical_source_id="PALMAS_DIARIO",
        adapter_class=PalmasAdapter,
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "PALMAS_PREV": SearchScope(
        code="PALMAS_PREV",
        name="PREVIPALMAS - Instituto de Previdência Social do Município de Palmas",
        entity_type="PREV",
        physical_source_id="PALMAS_DIARIO",
        adapter_class=PalmasAdapter,
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
    "TOCANTINS_SECAD": SearchScope(
        code="TOCANTINS_SECAD",
        name="Estado do Tocantins - SECAD",
        entity_type="STATE_ADMIN",
        physical_source_id="TOCANTINS_DOE",
        adapter_class=TocantinsDOEAdapter,
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "TOCANTINS_IGEPREV": SearchScope(
        code="TOCANTINS_IGEPREV",
        name="Estado do Tocantins - IGEPREV",
        entity_type="STATE_PREV",
        physical_source_id="TOCANTINS_DOE",
        adapter_class=TocantinsDOEAdapter,
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
}

# Compatibilidade interna: os códigos pesquisáveis continuam sendo tratados como
# adapters pelo restante da aplicação, mas vários escopos podem apontar para a
# mesma fonte física.
SOURCE_ADAPTERS: dict[str, Type[BaseDiarioAdapter]] = {
    code: scope.adapter_class for code, scope in SEARCH_SCOPES.items()
}


def get_registered_scope_codes() -> list[str]:
    """Lista todos os escopos existentes no código, independentemente do ambiente."""
    return list(SEARCH_SCOPES.keys())


def get_enabled_adapter_codes() -> list[str]:
    """Lista apenas os escopos habilitados pela configuração atual do ambiente."""
    return [code for code in settings.enabled_source_codes if code in SEARCH_SCOPES]


def get_scope(source_code: str) -> SearchScope:
    try:
        return SEARCH_SCOPES[source_code]
    except KeyError as exc:
        raise ValueError(f"Search scope not registered: {source_code}") from exc


def get_physical_source_id(source_code: str) -> str:
    return get_scope(source_code).physical_source_id


def category_allowed_for_scope(source_code: str, category: str) -> bool:
    return category in get_scope(source_code).relevant_categories


def get_adapter(source_code: str) -> BaseDiarioAdapter:
    return get_scope(source_code).adapter_class()


def get_adapters() -> list[BaseDiarioAdapter]:
    return [get_adapter(code) for code in get_enabled_adapter_codes()]


def get_scope_info(source_code: str) -> dict[str, object]:
    scope = get_scope(source_code)
    adapter = scope.adapter_class()
    physical = adapter.get_source_info()
    return {
        "id": scope.code,
        "code": scope.code,
        "name": scope.name,
        "city": physical.get("city", ""),
        "state": physical.get("state", ""),
        "entity_type": scope.entity_type,
        "official_url": physical.get("official_url", ""),
        "adapter_name": physical.get("adapter_name", ""),
        "active": True,
        "status": "ACTIVE",
        "physical_source_id": scope.physical_source_id,
        "enabled": scope.code in get_enabled_adapter_codes(),
    }


def list_registered_sources() -> list[dict[str, object]]:
    """Lista todos os escopos conhecidos pelo sistema, inclusive desabilitados."""
    return [get_scope_info(code) for code in get_registered_scope_codes()]


def list_sources() -> list[dict[str, object]]:
    """Lista apenas os escopos habilitados no ambiente atual."""
    return [get_scope_info(code) for code in get_enabled_adapter_codes()]
