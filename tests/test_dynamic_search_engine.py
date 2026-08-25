from pathlib import Path

import pytest

from app.adapters.palmas.diario import PalmasAdapter
from app.adapters.tocantins.diario import TocantinsDOEAdapter
from app.search_engine.config import SourceConfigDefinition, SourceConfigError
from app.search_engine.engine import DynamicSearchEngine
from app.search_engine.source_config_service import SourceConfigService
from app.search_engine.strategies import HttpStrategy, JsonStrategy
from app.database.models import Base, Source
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.api.routes.sources import diagnose_source


FIXTURE = Path(__file__).parent / "fixtures" / "palmas_search_results.html"


def test_palmas_dynamic_engine_matches_legacy_adapter() -> None:
    html = FIXTURE.read_text(encoding="utf-8")
    legacy = PalmasAdapter().list_editions("01/01/2026", "31/07/2026", html_text=html)
    dynamic = DynamicSearchEngine(SourceConfigService().get("PALMAS_DIARIO")).list_editions(
        "01/01/2026", "31/07/2026", html_text=html
    )

    assert dynamic == legacy
    assert DynamicSearchEngine(SourceConfigService().get("PALMAS_DIARIO")).normalize_metadata(dynamic[0]) == (
        PalmasAdapter().normalize_metadata(legacy[0])
    )


def test_palmas_dynamic_engine_preserves_explicit_zero_results() -> None:
    html = '<div class="alert">Nenhum registro encontrado.</div>'
    engine = DynamicSearchEngine(SourceConfigService().get("PALMAS_DIARIO"))
    assert engine.search_remote("SEM RESULTADO", "01/01/2026", "31/01/2026", html_text=html) == []


def test_tocantins_dynamic_engine_matches_legacy_adapter() -> None:
    html = """
    <h2>Resultados da busca</h2><table><tr>
      <td>Diário Oficial Nº 6845</td><td>12/02/2026</td>
      <td><a href="https://doe.to.gov.br/diario/12345/download">Baixar</a></td>
    </tr></table>
    """
    legacy = TocantinsDOEAdapter().search_remote(
        "JOAO SILVA", "12/02/2026", "12/02/2026", html_text=html
    )
    dynamic = DynamicSearchEngine(SourceConfigService().get("TOCANTINS_DOE")).search_remote(
        "JOAO SILVA", "12/02/2026", "12/02/2026", html_text=html
    )
    assert dynamic == legacy


def test_tocantins_dynamic_engine_formats_query_dates_for_portal() -> None:
    captured = {}

    class Response:
        text = "<h2>Resultados da busca</h2><table></table>"
        content = text.encode()

    class FakeHttp:
        def execute(self, method, url, **kwargs):
            captured.update(method=method, url=url, **kwargs)
            return Response()

    engine = DynamicSearchEngine(SourceConfigService().get("TOCANTINS_DOE"), http=FakeHttp())
    assert engine.search_remote("MARIA", "02/01/2026", "15/01/2026") == []
    assert captured["parameters"]["data-inicial"] == "2026-01-02"
    assert captured["parameters"]["data-final"] == "2026-01-15"
    assert captured["parameters"]["texto"] == "MARIA"


def test_invalid_configuration_fails_before_network_access() -> None:
    config = SourceConfigDefinition(
        source_id="BROKEN", name="Broken", city="", state="TO", entity_type="DIARY",
        base_url="https://example.invalid", search_path="/search", download_path_template="/download/no-placeholder",
    )
    with pytest.raises(SourceConfigError):
        DynamicSearchEngine(config)


def test_json_strategy_maps_nested_fields() -> None:
    parsed = JsonStrategy().parse(
        {"data": {"items": [{"id": 7, "meta": {"date": "01/01/2026"}}]}},
        {"items_path": "data.items", "fields": {"edition_id": "id", "publication_date": "meta.date"}},
    )
    assert parsed == [{"edition_id": 7, "publication_date": "01/01/2026"}]


def test_http_strategy_uses_post_body_without_disabling_tls(monkeypatch) -> None:
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

    def fake_request(method, url, **kwargs):
        captured.update(method=method, url=url, **kwargs)
        return Response()

    monkeypatch.setattr("app.search_engine.strategies.requests.request", fake_request)
    HttpStrategy().execute(
        "POST", "https://diariooficial.palmas.to.gov.br/search",
        parameters={"q": "Maria"}, headers={}, timeout=10,
    )

    assert captured["method"] == "POST"
    assert captured["data"] == {"q": "Maria"}
    assert "verify" not in captured


def test_source_config_validation_exposes_no_headers_or_credentials() -> None:
    result = SourceConfigService().validate("PALMAS_DIARIO")
    assert result["valid"] is True
    assert "headers" not in result["config"]


def test_every_physical_source_has_a_valid_central_configuration() -> None:
    service = SourceConfigService()
    for source_id in (
        "PALMAS_DIARIO",
        "TOCANTINS_DOE",
        "ARAGUAINA_DIARIO",
        "GURUPI_DIARIO",
        "CARIRI_DIARIO",
        "FORMOSO_DO_ARAGUAIA_DIARIO",
        "SAO_JOSE_DOS_CAMPOS_DIARIO",
        "GUARAI_DIARIO",
        "ARIQUEMES_DIARIO",
    ):
        assert service.validate(source_id)["valid"] is True


def test_dynamic_engine_applies_configured_discovery_optimizations() -> None:
    service = SourceConfigService()

    assert DynamicSearchEngine(service.get("PALMAS_DIARIO")).stop_after_first_success is True
    assert DynamicSearchEngine(service.get("TOCANTINS_DOE")).stop_after_first_success is True
    assert DynamicSearchEngine(service.get("ARAGUAINA_DIARIO"), exceptional_adapter=object()).stop_after_first_success is True
    assert DynamicSearchEngine(
        service.get("ARAGUAINA_DIARIO"), exceptional_adapter=object()
    ).max_remote_range_days == 366


def test_diagnostic_identifies_generic_and_exceptional_sources_without_live_network() -> None:
    palmas = diagnose_source("PALMAS_PREF")
    gurupi = diagnose_source("GURUPI_PREF")
    cariri = diagnose_source("CARIRI_PREF")
    assert palmas["mode"] == "dynamic_generic"
    assert gurupi["mode"] == "dynamic_exceptional"
    assert cariri["mode"] == "dynamic_platform"
    assert "connection" not in palmas
    assert "connection" not in gurupi
    assert "connection" not in cariri


def test_source_config_can_be_persisted_and_loaded_as_override() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    definition = SourceConfigService().get("PALMAS_DIARIO")
    session.add(Source(
        id=definition.source_id, code=definition.source_id, name=definition.name,
        city=definition.city, state=definition.state, entity_type=definition.entity_type,
        official_url=definition.base_url, adapter_name="PalmasAdapter", active=True, status="ACTIVE",
    ))
    session.commit()

    loaded = SourceConfigService(session).save(definition)

    assert loaded == definition
