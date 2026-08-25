from __future__ import annotations

from dataclasses import dataclass
from typing import Type

from app.adapters.araguaina.diario import AraguainaDiarioAdapter
from app.adapters.base import BaseDiarioAdapter
from app.adapters.gurupi.diario import GurupiDiarioAdapter
from app.adapters.palmas.diario import PalmasAdapter
from app.adapters.tocantins.diario import TocantinsDOEAdapter
from app.core.config import settings
from app.search_engine.engine import DynamicSearchEngine
from app.search_engine.source_config_service import SourceConfigService


@dataclass(frozen=True)
class SearchScope:
    code: str
    name: str
    entity_type: str
    physical_source_id: str
    relevant_categories: frozenset[str]


# Folha ativa: fatos funcionais que podem alterar vínculo, exercício, lotação,
# pagamento ou permanência do servidor. Eventos genéricos/operacionais não
# entram aqui apenas por aparecerem em planilhas internas.
FUNCTIONAL_CATEGORIES = frozenset(
    {
        "EXONERATION",
        "DISMISSAL",
        "SEPARATION",
        "VACANCY",
        "ABANDONMENT_OF_POSITION",
        "DEATH",
        "SUSPENSION",
        "RELEVANT_LEAVE",
        "CESSION",
        "MUNICIPAL_TO_STATE",
        "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT",
        "FUNCTION_DISPENSATION",
        "DESIGNATION",
        "EXCLUSION",
    }
)

# Previdência: fatos que podem alterar a existência, continuidade ou pagamento
# do benefício. Não herdamos automaticamente licenças, cessões ou designações
# da folha ativa.
PREVIDENCIARY_CATEGORIES = frozenset(
    {
        "RETIREMENT",
        "PENSION",
        "DEATH",
        "SUSPENSION",
        "EXCLUSION",
    }
)


SEARCH_SCOPES: dict[str, SearchScope] = {
    "PALMAS_PREF": SearchScope(
        code="PALMAS_PREF",
        name="Prefeitura de Palmas",
        entity_type="PREF",
        physical_source_id="PALMAS_DIARIO",
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "PALMAS_PREV": SearchScope(
        code="PALMAS_PREV",
        name="PREVIPALMAS - Instituto de Previdência Social do Município de Palmas",
        entity_type="PREV",
        physical_source_id="PALMAS_DIARIO",
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
    "TOCANTINS_SECAD": SearchScope(
        code="TOCANTINS_SECAD",
        name="Estado do Tocantins - SECAD",
        entity_type="STATE_ADMIN",
        physical_source_id="TOCANTINS_DOE",
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "TOCANTINS_IGEPREV": SearchScope(
        code="TOCANTINS_IGEPREV",
        name="Estado do Tocantins - IGEPREV",
        entity_type="STATE_PREV",
        physical_source_id="TOCANTINS_DOE",
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
    "ARAGUAINA_PREF": SearchScope(
        code="ARAGUAINA_PREF",
        name="Prefeitura de Araguaína",
        entity_type="PREF",
        physical_source_id="ARAGUAINA_DIARIO",
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "ARAGUAINA_PREV": SearchScope(
        code="ARAGUAINA_PREV",
        name="IMPAR - Instituto de Previdência e Assistência dos Servidores de Araguaína",
        entity_type="PREV",
        physical_source_id="ARAGUAINA_DIARIO",
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
    "GURUPI_PREF": SearchScope(
        code="GURUPI_PREF",
        name="Prefeitura de Gurupi",
        entity_type="PREF",
        physical_source_id="GURUPI_DIARIO",
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "GURUPI_PREV": SearchScope(
        code="GURUPI_PREV",
        name="GURUPIPREV - Instituto de Previdência Social do Município de Gurupi",
        entity_type="PREV",
        physical_source_id="GURUPI_DIARIO",
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
    "CARIRI_PREF": SearchScope(
        code="CARIRI_PREF",
        name="Prefeitura de Cariri do Tocantins",
        entity_type="PREF",
        physical_source_id="CARIRI_DIARIO",
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "CARIRI_PREV": SearchScope(
        code="CARIRI_PREV",
        name="RPPS do Município de Cariri do Tocantins",
        entity_type="PREV",
        physical_source_id="CARIRI_DIARIO",
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
    "SAO_JOSE_DOS_CAMPOS_PREF": SearchScope(
        code="SAO_JOSE_DOS_CAMPOS_PREF",
        name="Prefeitura de São José dos Campos",
        entity_type="PREF",
        physical_source_id="SAO_JOSE_DOS_CAMPOS_DIARIO",
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "SAO_JOSE_DOS_CAMPOS_PREV": SearchScope(
        code="SAO_JOSE_DOS_CAMPOS_PREV",
        name="IPSM - Instituto de Previdência do Servidor Municipal de São José dos Campos",
        entity_type="PREV",
        physical_source_id="SAO_JOSE_DOS_CAMPOS_DIARIO",
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
    "FORMOSO_DO_ARAGUAIA_PREF": SearchScope(
        code="FORMOSO_DO_ARAGUAIA_PREF",
        name="Prefeitura de Formoso do Araguaia",
        entity_type="PREF",
        physical_source_id="FORMOSO_DO_ARAGUAIA_DIARIO",
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "FORMOSO_DO_ARAGUAIA_PREV": SearchScope(
        code="FORMOSO_DO_ARAGUAIA_PREV",
        name="FORMOSO PREV - Instituto de Previdência Social",
        entity_type="PREV",
        physical_source_id="FORMOSO_DO_ARAGUAIA_DIARIO",
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
    "ARIQUEMES_PREF": SearchScope(
        code="ARIQUEMES_PREF",
        name="Prefeitura Municipal de Ariquemes",
        entity_type="PREF",
        physical_source_id="ARIQUEMES_DIARIO",
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "ARIQUEMES_PREV": SearchScope(
        code="ARIQUEMES_PREV",
        name="IPEMA - Instituto de Previdência do Município de Ariquemes",
        entity_type="PREV",
        physical_source_id="ARIQUEMES_DIARIO",
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
    "GUARAI_PREF": SearchScope(
        code="GUARAI_PREF",
        name="Prefeitura Municipal de Guaraí",
        entity_type="PREF",
        physical_source_id="GUARAI_DIARIO",
        relevant_categories=FUNCTIONAL_CATEGORIES,
    ),
    "GUARAI_PREV": SearchScope(
        code="GUARAI_PREV",
        name="Guaraí-PREV - Fundo Municipal de Previdência Social",
        entity_type="PREV",
        physical_source_id="GUARAI_DIARIO",
        relevant_categories=PREVIDENCIARY_CATEGORIES,
    ),
}

PHYSICAL_LEGACY_ADAPTERS: dict[str, Type[BaseDiarioAdapter]] = {
    "PALMAS_DIARIO": PalmasAdapter,
    "TOCANTINS_DOE": TocantinsDOEAdapter,
    "ARAGUAINA_DIARIO": AraguainaDiarioAdapter,
    "GURUPI_DIARIO": GurupiDiarioAdapter,
}

# Kept for callers that import the old registry constant. Runtime resolution
# below always returns DynamicSearchEngine.
SOURCE_ADAPTERS: dict[str, Type[BaseDiarioAdapter]] = {
    code: PHYSICAL_LEGACY_ADAPTERS.get(scope.physical_source_id, DynamicSearchEngine)
    for code, scope in SEARCH_SCOPES.items()
}


def get_registered_scope_codes() -> list[str]:
    return list(SEARCH_SCOPES.keys())


def get_enabled_adapter_codes() -> list[str]:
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
    scope = get_scope(source_code)
    config = SourceConfigService().get(scope.physical_source_id)
    exceptional_adapter: BaseDiarioAdapter | None = None
    if config.behavior != "generic" and scope.physical_source_id in PHYSICAL_LEGACY_ADAPTERS:
        exceptional_adapter = PHYSICAL_LEGACY_ADAPTERS[scope.physical_source_id]()
    return DynamicSearchEngine(config, exceptional_adapter=exceptional_adapter)


def get_adapters() -> list[BaseDiarioAdapter]:
    return [get_adapter(code) for code in get_enabled_adapter_codes()]


def get_scope_info(source_code: str) -> dict[str, object]:
    scope = get_scope(source_code)
    adapter = get_adapter(source_code)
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
    return [get_scope_info(code) for code in get_registered_scope_codes()]


def list_sources() -> list[dict[str, object]]:
    return [get_scope_info(code) for code in get_enabled_adapter_codes()]
