from __future__ import annotations

from datetime import datetime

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
                "titulo": "PORTARIA 10",
                "texto": "<p>EXONERAR MARIA TESTE.</p>",
                "diario": {
                    "id": 15313,
                    "numero": "128",
                    "numeroAno": "128/2026",
                    "data": "2026-08-21",
                    "midias": [{"url": "https://diariooficial.s3.us-east-2.amazonaws.com/test.pdf"}],
                }
            },
            {
                "titulo": "PORTARIA 11",
                "texto": "<p>NOMEAR JOAO TESTE.</p>",
                "diario": {
                    "id": 15313,
                    "numero": "128",
                    "numeroAno": "128/2026",
                    "data": "2026-08-21",
                    "midias": [{"url": "https://diariooficial.s3.us-east-2.amazonaws.com/test.pdf"}],
                },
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
    assert "EXONERAR MARIA TESTE" in results[0]["content_text"]
    assert "NOMEAR JOAO TESTE" in results[0]["content_text"]
    assert results[0]["content_page"] == "ATO"
    assert strategy.resolve_download_url("15313").endswith("/test.pdf")
    assert http.calls[0][2]["parameters"]["search"] == "MARIA"


def test_sjc_strategy_uses_phrase_period_and_normalizes_edition() -> None:
    payload = {
        "hits": {
            "total": 2,
            "hits": [
                {
                    "_source": {
                        "diario_id": 2807,
                        "data": "2026-08-24",
                        "pagina": 17,
                        "conteudo": "<p>PORTARIA. APOSENTAR MARIA BENEDITA.</p>",
                    },
                    "suplemento": "Edição 3.773",
                },
                {
                    "_source": {
                        "diario_id": 2807,
                        "data": "2026-08-24",
                        "pagina": 18,
                        "conteudo": "<p>RETIFICAÇÃO REFERENTE A MARIA BENEDITA.</p>",
                    },
                    "suplemento": "Edição 3.773",
                },
            ],
        }
    }
    http = FakeHttp([FakeResponse(payload)])
    strategy = SjcPortalStrategy(SourceConfigService().get("SAO_JOSE_DOS_CAMPOS_DIARIO"), http)

    results = strategy.search_remote("MARIA BENEDITA", "01/08/2026", "24/08/2026")

    assert results[0]["edition_id"] == "2807"
    assert results[0]["edition_number"] == "3773"
    assert results[0]["file_url"].endswith("/portal/edicoes/download/2807")
    assert "PORTARIA. APOSENTAR MARIA BENEDITA." in results[0]["content_text"]
    assert "RETIFICAÇÃO REFERENTE A MARIA BENEDITA." in results[0]["content_text"]
    assert results[0]["content_page"] == "17, 18"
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


def test_wordpress_historical_search_skips_unindexed_pdfs_and_warns() -> None:
    payload = [
        {
            "id": 54341,
            "date": "2025-08-24T17:56:37",
            "link": "https://guarai.to.gov.br/portal/edicao-2361/",
            "title": {"rendered": "Edição Ordinária 2.361"},
            "content": {
                "rendered": (
                    '<a href="https://guarai.to.gov.br/portal/wp-content/uploads/DOM-2361.pdf">PDF</a>'
                    "<div>ATO SEM O NOME PESQUISADO.</div>"
                )
            },
        }
    ]
    http = FakeHttp([FakeResponse(payload, headers={"X-WP-TotalPages": "1"})])
    strategy = WordPressDiaryPortalStrategy(SourceConfigService().get("GUARAI_DIARIO"), http)

    results = strategy.search_remote("MARIA TESTE", "01/01/2024", "25/08/2026")

    assert results == []
    assert "indexação em lote" in str(strategy.get_discovery_warning())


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


def test_sigpub_strategy_partitions_historical_periods() -> None:
    responses = [
        FakeResponse(text='<input name="busca_avancada[_token]" value="token-shared">'),
        *(FakeResponse(text="<table></table>") for _index in range(6)),
    ]
    session = FakeSession(responses)
    strategy = SigpubPortalStrategy(
        SourceConfigService().get("ARIQUEMES_DIARIO"), FakeHttp([]), session=session
    )

    assert strategy.search_remote("MARIA TESTE", "01/01/2024", "25/08/2026") == []

    searches = [call for call in session.calls if "params" in call[2]]
    assert len(searches) == 6
    assert len(session.calls) == 7
    for _method, _url, kwargs in searches:
        params = kwargs["params"]
        start = datetime.strptime(params["busca_avancada[dataInicio]"], "%d/%m/%Y")
        end = datetime.strptime(params["busca_avancada[dataFim]"], "%d/%m/%Y")
        assert (end - start).days <= 179
        assert params["busca_avancada[_token]"] == "token-shared"
    assert searches[0][2]["params"]["busca_avancada[dataInicio]"] == "01/01/2024"
    assert searches[-1][2]["params"]["busca_avancada[dataFim]"] == "25/08/2026"


def test_sigpub_preloads_candidate_articles_with_bounded_workers(monkeypatch) -> None:
    created_sessions = []

    class ContextSession(FakeSession):
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

    def session_factory():
        session = ContextSession(
            [
                FakeResponse(
                    text=(
                        '<article><div id="materia">PORTARIA. EXONERAR MARIA TESTE.'
                        " Matéria publicada no Diário Oficial. Edição 100</div></article>"
                    ),
                    url="https://www.diariomunicipal.com.br/arom/materia/TESTE/hash",
                )
            ]
        )
        created_sessions.append(session)
        return session

    strategy = SigpubPortalStrategy(
        SourceConfigService().get("ARIQUEMES_DIARIO"),
        FakeHttp([]),
        session=FakeSession([]),
    )
    monkeypatch.setattr("app.search_engine.portals.requests.Session", session_factory)
    items = [
        {
            "edition_id": f"CODE{index}",
            "content_url": f"https://www.diariomunicipal.com.br/arom/load/CODE{index}",
        }
        for index in range(2)
    ]

    strategy.preload_candidate_texts(items)

    assert len(created_sessions) == 2
    assert all("EXONERAR MARIA TESTE" in str(item.get("content_text")) for item in items)
