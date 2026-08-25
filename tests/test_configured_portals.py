from __future__ import annotations

from app.search_engine.portals import (
    NucleoGovPortalStrategy,
    SigpubPortalStrategy,
    SjcPortalStrategy,
    WordPressDiaryPortalStrategy,
)
from app.search_engine.source_config_service import SourceConfigService


class FakeResponse:
    def __init__(self, payload=None, *, text="", headers=None, url="https://example.invalid"):
        self._payload = payload
        self.text = text
        self.headers = headers or {}
        self.url = url

    def json(self):
        return self._payload

    def raise_for_status(self):
        return None


class FakeHttp:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def execute(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.responses.pop(0)


def test_nucleogov_strategy_maps_search_results_and_filters_period() -> None:
    payload = {
        "data": [
            {
                "diario": {
                    "id": 15313,
                    "numero": "128",
                    "numeroAno": "128/2026",
                    "data": "2026-08-21",
                    "midias": [{"url": "https://diariooficial.s3.us-east-2.amazonaws.com/test.pdf"}],
                }
            },
            {
                "diario": {
                    "id": 12000,
                    "numero": "90",
                    "data": "2026-07-30",
                    "midias": [{"url": "https://diariooficial.s3.us-east-2.amazonaws.com/old.pdf"}],
                }
            },
        ],
        "last_page": 1,
    }
    http = FakeHttp([FakeResponse(payload)])
    strategy = NucleoGovPortalStrategy(SourceConfigService().get("CARIRI_DIARIO"), http)

    results = strategy.search_remote("MARIA", "01/08/2026", "24/08/2026")

    assert [item["edition_id"] for item in results] == ["15313"]
    assert results[0]["edition_number"] == "128/2026"
    assert strategy.resolve_download_url("15313").endswith("/test.pdf")
    assert http.calls[0][2]["parameters"]["search"] == "MARIA"


def test_sjc_strategy_uses_phrase_period_and_normalizes_edition() -> None:
    payload = {
        "hits": {
            "total": 1,
            "hits": [
                {
                    "_source": {"diario_id": 2807, "data": "2026-08-24"},
                    "suplemento": "Edição 3.773",
                }
            ],
        }
    }
    http = FakeHttp([FakeResponse(payload)])
    strategy = SjcPortalStrategy(SourceConfigService().get("SAO_JOSE_DOS_CAMPOS_DIARIO"), http)

    results = strategy.search_remote("MARIA BENEDITA", "01/08/2026", "24/08/2026")

    assert results[0]["edition_id"] == "2807"
    assert results[0]["edition_number"] == "3773"
    assert results[0]["file_url"].endswith("/portal/edicoes/download/2807")
    assert "/di:2026-08-01/df:2026-08-24/" in http.calls[0][1]
    assert http.calls[0][2]["parameters"]["q"] == '"MARIA BENEDITA"'


def test_wordpress_strategy_returns_official_text_and_pdf() -> None:
    payload = [
        {
            "id": 54341,
            "date": "2026-08-24T17:56:37",
            "link": "https://guarai.to.gov.br/portal/edicao-2361/",
            "title": {"rendered": "Edição Ordinária 2.361 de 24 de agosto de 2026"},
            "content": {
                "rendered": (
                    '<a href="https://guarai.to.gov.br/portal/wp-content/uploads/2026/08/DOM-2361.pdf">PDF</a>'
                    '<div>PORTARIA. APOSENTAR MARIA TESTE.</div>'
                )
            },
        }
    ]
    http = FakeHttp([FakeResponse(payload, headers={"X-WP-TotalPages": "1"})])
    strategy = WordPressDiaryPortalStrategy(SourceConfigService().get("GUARAI_DIARIO"), http)

    results = strategy.search_remote("MARIA TESTE", "24/08/2026", "24/08/2026")

    assert results[0]["edition_number"] == "2361"
    assert results[0]["content_text"].endswith("PORTARIA. APOSENTAR MARIA TESTE.")
    assert results[0]["file_url"].endswith("DOM-2361.pdf")
    assert http.calls[0][2]["parameters"]["categories"] == 90


class FakeSession:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.responses.pop(0)


def test_sigpub_strategy_uses_csrf_entity_filter_and_official_article_text() -> None:
    initial = FakeResponse(text='<input name="busca_avancada[_token]" value="token-123">')
    results_html = """
    <table><tr><td><a href="/arom/load/AB12CD34">Prefeitura Municipal de Ariquemes</a></td>
    <td><a href="/arom/load/AB12CD34">PORTARIA DE APOSENTADORIA</a></td>
    <td><a href="/arom/load/AB12CD34">IPEMA</a></td>
    <td><a href="/arom/load/AB12CD34">03-08-2026</a></td></tr></table>
    """
    search = FakeResponse(text=results_html)
    article = FakeResponse(
        text=(
            '<article><div id="materia" class="materia">'
            'PORTARIA. APOSENTAR MARIA TESTE.<hr>'
            'Matéria publicada no Diário Oficial no dia 03/08/2026. Edição 4289'
            '</div></article>'
        ),
        url="https://www.diariomunicipal.com.br/arom/materia/AB12CD34/hash",
    )
    session = FakeSession([initial, search, article])
    strategy = SigpubPortalStrategy(
        SourceConfigService().get("ARIQUEMES_DIARIO"), FakeHttp([]), session=session
    )

    results = strategy.search_remote("MARIA TESTE", "01/08/2026", "24/08/2026")
    content = strategy.load_candidate_text(results[0])

    assert results[0]["edition_id"] == "AB12CD34"
    assert results[0]["edition_number"] == "4289"
    assert "APOSENTAR MARIA TESTE" in content
    search_params = session.calls[1][2]["params"]
    assert search_params["busca_avancada[entidadeUsuaria]"] == 1211
    assert search_params["busca_avancada[_token]"] == "token-123"
