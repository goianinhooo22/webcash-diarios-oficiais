from __future__ import annotations

from typing import Any

from app.search_engine.config import SourceConfigDefinition


PALMAS_CONFIG = SourceConfigDefinition(
    source_id="PALMAS_DIARIO",
    name="Diário Oficial do Município de Palmas",
    city="Palmas",
    state="TO",
    entity_type="DIARY",
    base_url="https://diariooficial.palmas.to.gov.br",
    search_path="/resultado-pesquisa/",
    list_path="/resultado-pesquisa/",
    download_path_template="/download/diario/{edition_id}/",
    request={
        "headers": {"User-Agent": "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"},
        "stop_after_first_success": True,
        "search_params": {"opcao": "texto", "texto": "{query}", "dt_inicial": "{start_date}", "dt_final": "{end_date}"},
        "list_params": {"opcao": "datas", "dt_inicial": "{start_date}", "dt_final": "{end_date}"},
    },
    parsing={
        "row_pattern": r"<tr\b[^>]*>(.*?)</tr>",
        "edition_id_pattern": r"/download/diario/(\d+)/",
        "date_pattern": r"\b(\d{2}/\d{2}/\d{4})\b",
        "edition_number_pattern": r"(?<!\d)(\d{3,6})(?!\d)",
        "no_results_patterns": [
            r"nenhum\s+registro\s+encontrado", r"nenhum\s+resultado",
            r"nenhuma\s+ocorr[eê]ncia", r"\b0\s+resultados?\b", r"sem\s+resultados",
        ],
        "zero_results_first": True,
    },
    normalization={"date_format": "%d/%m/%Y"},
    legacy_adapter_name="PalmasAdapter",
)


TOCANTINS_CONFIG = SourceConfigDefinition(
    source_id="TOCANTINS_DOE",
    name="Diário Oficial do Estado do Tocantins",
    city="Palmas",
    state="TO",
    entity_type="DIARY",
    base_url="https://diariooficial.to.gov.br",
    search_path="/busca",
    list_path="/busca",
    download_base_url="https://doe.to.gov.br",
    download_path_template="/diario/{edition_id}/download",
    request={
        "headers": {"User-Agent": "WebCash-DiariosOficiais/0.2 (+auditoria de publicacoes oficiais)"},
        "stop_after_first_success": True,
        "search_params": {"por": "texto", "texto": "{query}", "data-inicial": "{start_date}", "data-final": "{end_date}"},
        "list_params": {"por": "texto", "texto": "", "data-inicial": "{start_date}", "data-final": "{end_date}"},
        "date_input_formats": ["%d/%m/%Y", "%Y-%m-%d"],
        "date_output_format": "%Y-%m-%d",
    },
    parsing={
        "row_pattern": r"<tr\b[^>]*>(.*?)</tr>",
        "edition_id_pattern": r"(?:https?://doe\.to\.gov\.br)?/diario/(\d+)/download",
        "date_pattern": r"\b(\d{2}/\d{2}/\d{4})\b",
        "edition_number_pattern": r"N[ºo°]?\s*([0-9]{3,6})",
        "no_results_patterns": [r"resultados\s+da\s+busca"],
    },
    normalization={"date_format": "%d/%m/%Y"},
    legacy_adapter_name="TocantinsDOEAdapter",
)

ARAGUAINA_CONFIG = SourceConfigDefinition(
    source_id="ARAGUAINA_DIARIO", name="Diário Oficial do Município de Araguaína",
    city="Araguaína", state="TO", entity_type="DIARY",
    base_url="https://diariooficial.araguaina.to.gov.br",
    search_path="/publico/site-institucional/busca",
    list_path="/publico/diario/calendario",
    download_path_template="/arquivo/{edition_id}", parser="JSON",
    behavior="araguaina_api", legacy_adapter_name="AraguainaDiarioAdapter",
    request={"stop_after_first_success": True, "max_remote_range_days": 366},
)

GURUPI_CONFIG = SourceConfigDefinition(
    source_id="GURUPI_DIARIO", name="Diário Oficial do Município de Gurupi",
    city="Gurupi", state="TO", entity_type="DIARY",
    base_url="https://diariooficial.gurupi.to.gov.br",
    search_path="/diarios-oficiais", list_path="/diarios-oficiais",
    download_path_template="/publicacoes/{edition_id}/visualizar",
    behavior="gurupi_portal", legacy_adapter_name="GurupiDiarioAdapter",
    request={"max_pages": 500},
)

CARIRI_CONFIG = SourceConfigDefinition(
    source_id="CARIRI_DIARIO",
    name="Diário Oficial do Município de Cariri do Tocantins",
    city="Cariri do Tocantins",
    state="TO",
    entity_type="DIARY",
    base_url="https://dom.cariri.to.gov.br",
    search_path="/api/materias",
    list_path="/api/diarios",
    download_path_template="/api/diarios/{edition_id}",
    parser="JSON",
    behavior="nucleogov_api",
    legacy_adapter_name="NucleoGovPortalStrategy",
    request={
        "headers": {"User-Agent": "WebCash-DiariosOficiais/0.4 (+auditoria de publicacoes oficiais)"},
        "per_page": 100,
        "max_pages": 20,
    },
    normalization={"date_format": "%Y-%m-%d"},
)

FORMOSO_DO_ARAGUAIA_CONFIG = SourceConfigDefinition(
    source_id="FORMOSO_DO_ARAGUAIA_DIARIO",
    name="Diário Oficial do Município de Formoso do Araguaia",
    city="Formoso do Araguaia",
    state="TO",
    entity_type="DIARY",
    base_url="https://diario.formosodoaraguaia.to.gov.br",
    search_path="/api/materias",
    list_path="/api/diarios",
    download_path_template="/api/diarios/{edition_id}",
    parser="JSON",
    behavior="nucleogov_api",
    legacy_adapter_name="NucleoGovPortalStrategy",
    request={
        "headers": {"User-Agent": "WebCash-DiariosOficiais/0.4 (+auditoria de publicacoes oficiais)"},
        "per_page": 100,
        "max_pages": 20,
    },
    normalization={"date_format": "%Y-%m-%d"},
)

SAO_JOSE_DOS_CAMPOS_CONFIG = SourceConfigDefinition(
    source_id="SAO_JOSE_DOS_CAMPOS_DIARIO",
    name="Diário do Município de São José dos Campos",
    city="São José dos Campos",
    state="SP",
    entity_type="DIARY",
    base_url="https://diariodomunicipio.sjc.sp.gov.br",
    search_path="/busca/busca/buscar/query/{page}/di:{start_date}/df:{end_date}/",
    list_path="/apifront/portal/edicoes/edicoes_from_data/",
    download_path_template="/portal/edicoes/download/{edition_id}",
    parser="JSON",
    behavior="sjc_portal",
    legacy_adapter_name="SjcPortalStrategy",
    request={
        "headers": {"User-Agent": "WebCash-DiariosOficiais/0.4 (+auditoria de publicacoes oficiais)"},
        "page_size": 10,
        "max_pages": 50,
        "date_lookup_path_template": "/apifront/portal/edicoes/edicoes_from_data/{date}.json",
    },
    normalization={"date_format": "%Y-%m-%d"},
)

GUARAI_CONFIG = SourceConfigDefinition(
    source_id="GUARAI_DIARIO",
    name="Diário Oficial do Município de Guaraí",
    city="Guaraí",
    state="TO",
    entity_type="DIARY",
    base_url="https://guarai.to.gov.br",
    search_path="/portal/wp-json/wp/v2/posts",
    list_path="/portal/wp-json/wp/v2/posts",
    download_path_template="/portal/?p={edition_id}",
    parser="JSON",
    behavior="wordpress_diary",
    legacy_adapter_name="WordPressDiaryPortalStrategy",
    request={
        "headers": {"User-Agent": "WebCash-DiariosOficiais/0.4 (+auditoria de publicacoes oficiais)"},
        "category_id": 90,
        "per_page": 100,
        "max_pages": 20,
        "max_pdf_fallback_days": 31,
    },
    normalization={"date_format": "%Y-%m-%d"},
)

ARIQUEMES_CONFIG = SourceConfigDefinition(
    source_id="ARIQUEMES_DIARIO",
    name="Diário Oficial dos Municípios de Rondônia - Ariquemes",
    city="Ariquemes",
    state="RO",
    entity_type="DIARY",
    base_url="https://www.diariomunicipal.com.br",
    search_path="/arom/pesquisar",
    list_path="/arom/pesquisar",
    download_path_template="/arom/load/{edition_id}",
    parser="HTML",
    behavior="sigpub_portal",
    legacy_adapter_name="SigpubPortalStrategy",
    request={
        "headers": {"User-Agent": "WebCash-DiariosOficiais/0.4 (+auditoria de publicacoes oficiais)"},
        "entity_id": 1211,
        "max_pages": 20,
        "max_range_days": 180,
        "preload_content_workers": 6,
    },
    normalization={"date_format": "%d/%m/%Y"},
)


BUILTIN_CONFIGS = {
    item.source_id: item
    for item in (
        PALMAS_CONFIG,
        TOCANTINS_CONFIG,
        ARAGUAINA_CONFIG,
        GURUPI_CONFIG,
        CARIRI_CONFIG,
        FORMOSO_DO_ARAGUAIA_CONFIG,
        SAO_JOSE_DOS_CAMPOS_CONFIG,
        GUARAI_CONFIG,
        ARIQUEMES_CONFIG,
    )
}


class SourceConfigService:
    """Loads DB overrides when supplied and otherwise uses versioned defaults."""

    def __init__(self, session: Any | None = None) -> None:
        self._session = session

    def get(self, source_id: str) -> SourceConfigDefinition:
        if self._session is not None:
            from app.database.models.source import Source
            from app.database.models.source_config import SourceConfig

            row = self._session.get(SourceConfig, source_id)
            if row is not None:
                source = self._session.get(Source, source_id)
                if source is None:
                    raise ValueError(f"Source {source_id} does not exist")
                definition = SourceConfigDefinition(
                    source_id=source_id, name=source.name, city=source.city, state=source.state,
                    entity_type=source.entity_type, base_url=row.base_url, search_path=row.search_path,
                    list_path=row.list_path, download_path_template=row.download_path_template,
                    download_base_url=row.download_base_url,
                    transport=row.transport, parser=row.parser, enabled=row.enabled, version=row.version,
                    behavior=row.behavior, legacy_adapter_name=source.adapter_name,
                    request=dict(row.request_config or {}), parsing=dict(row.parser_config or {}),
                    normalization=dict(row.normalization_config or {}),
                )
                definition.assert_valid()
                return definition
        try:
            definition = BUILTIN_CONFIGS[source_id]
        except KeyError as exc:
            raise ValueError(f"Source configuration not found: {source_id}") from exc
        definition.assert_valid()
        return definition

    def validate(self, source_id: str) -> dict[str, object]:
        try:
            definition = self.get(source_id)
        except (ValueError, TypeError) as exc:
            return {"valid": False, "source_id": source_id, "errors": [str(exc)]}
        return {"valid": True, "source_id": source_id, "errors": [], "config": definition.public_dict()}

    def save(self, definition: SourceConfigDefinition) -> SourceConfigDefinition:
        """Persist a validated override; secret material must live outside this JSON."""
        if self._session is None:
            raise ValueError("A database session is required to save source configuration")
        definition.assert_valid()

        from app.database.models.source import Source
        from app.database.models.source_config import SourceConfig

        if self._session.get(Source, definition.source_id) is None:
            raise ValueError(f"Source {definition.source_id} must exist before its configuration")
        row = self._session.get(SourceConfig, definition.source_id) or SourceConfig(source_id=definition.source_id)
        row.enabled = definition.enabled
        row.version = definition.version
        row.transport = definition.transport.upper()
        row.parser = definition.parser.upper()
        row.behavior = definition.behavior
        row.base_url = definition.base_url
        row.search_path = definition.search_path
        row.list_path = definition.list_path
        row.download_path_template = definition.download_path_template
        row.download_base_url = definition.download_base_url
        row.request_config = dict(definition.request)
        row.parser_config = dict(definition.parsing)
        row.normalization_config = dict(definition.normalization)
        self._session.add(row)
        self._session.commit()
        return self.get(definition.source_id)
