from datetime import datetime

import pytest

from app.adapters.gurupi.diario import GurupiDiarioAdapter
from app.core.exceptions import SourceStructureChangedError


FIXTURE = """
<html><body>
<div wire:key="1548">
  <div>Edição Normal Nº 1543</div>
  <span>11/08/2026</span>
  <a href="/publicacoes/1548/visualizar">Visualizar</a>
</div>
<div wire:key="1547">
  <div>Edição Normal Nº 1542</div>
  <span>10/08/2026</span>
  <a href="https://diariooficial.gurupi.to.gov.br/publicacoes/1547/visualizar">Visualizar</a>
</div>
</body></html>
"""


def test_source_info_uses_single_physical_gurupi_diary() -> None:
    adapter = GurupiDiarioAdapter()
    info = adapter.get_source_info()

    assert info["id"] == "GURUPI_DIARIO"
    assert info["code"] == "GURUPI_DIARIO"
    assert info["city"] == "Gurupi"
    assert info["state"] == "TO"
    assert info["entity_type"] == "DIARY"


def test_list_editions_parses_card_metadata_and_filters_period() -> None:
    adapter = GurupiDiarioAdapter()

    results = adapter.list_editions("11/08/2026", "11/08/2026", html_text=FIXTURE)

    assert len(results) == 1
    assert results[0]["edition_number"] == "1543"
    assert results[0]["publication_date"] == datetime(2026, 8, 11)
    assert results[0]["edition_id"] == "1548"
    assert results[0]["source_record_id"] == "1548"
    assert results[0]["original_url"] == (
        "https://diariooficial.gurupi.to.gov.br/publicacoes/1548/visualizar"
    )


def test_search_remote_is_intentionally_empty_until_livewire_contract_is_needed() -> None:
    adapter = GurupiDiarioAdapter()

    assert adapter.search_remote("SERVIDOR TESTE", "01/08/2026", "11/08/2026") == []


def test_listing_url_uses_normal_get_pagination() -> None:
    adapter = GurupiDiarioAdapter()

    assert adapter._listing_url(1) == "https://diariooficial.gurupi.to.gov.br/diarios-oficiais"
    assert adapter._listing_url(2) == "https://diariooficial.gurupi.to.gov.br/diarios-oficiais?page=2"


def test_publication_id_must_be_numeric() -> None:
    adapter = GurupiDiarioAdapter()

    assert adapter._validate_publication_id("1548") == "1548"
    with pytest.raises(ValueError, match="Invalid Gurupi publication id"):
        adapter._validate_publication_id("https://example.com/a.pdf")


def test_download_rejects_non_official_pdf_host() -> None:
    adapter = GurupiDiarioAdapter()

    with pytest.raises(ValueError):
        adapter._download_pdf("https://example.com/file.pdf")


def test_parse_cards_ignores_card_without_date_or_edition() -> None:
    adapter = GurupiDiarioAdapter()
    html = '<div wire:key="99"><a href="/publicacoes/99/visualizar">Visualizar</a></div>'

    assert adapter._parse_cards(html) == []


def test_list_editions_rejects_invalid_period() -> None:
    adapter = GurupiDiarioAdapter()

    with pytest.raises(ValueError, match="end_date"):
        adapter.list_editions("12/08/2026", "11/08/2026", html_text=FIXTURE)


def test_resolve_pdf_url_rejects_redirect_without_location(monkeypatch) -> None:
    adapter = GurupiDiarioAdapter()

    class FakeResponse:
        status_code = 302
        headers = {}
        content = b""

        def raise_for_status(self) -> None:
            return None

    monkeypatch.setattr("app.adapters.gurupi.diario.requests.get", lambda *args, **kwargs: FakeResponse())

    with pytest.raises(SourceStructureChangedError, match="Location"):
        adapter._resolve_pdf_url(
            "https://diariooficial.gurupi.to.gov.br/publicacoes/1548/visualizar"
        )


def test_download_follows_redirect_without_downloading_pdf_twice(monkeypatch) -> None:
    adapter = GurupiDiarioAdapter()
    calls = []

    class FakeResponse:
        def __init__(self, status_code, *, headers=None, content=b""):
            self.status_code = status_code
            self.headers = headers or {}
            self.content = content

        def raise_for_status(self) -> None:
            return None

    def fake_get(url, **kwargs):
        calls.append((url, kwargs))
        if kwargs.get("allow_redirects") is False:
            return FakeResponse(302, headers={"Location": "/arquivos/edicao-1548.pdf"})
        return FakeResponse(200, content=b"%PDF-single-download")

    monkeypatch.setattr("app.adapters.gurupi.diario.requests.get", fake_get)

    assert adapter.download_edition("1548") == b"%PDF-single-download"
    assert len(calls) == 2
    assert sum(1 for _url, kwargs in calls if kwargs.get("allow_redirects") is not False) == 1
