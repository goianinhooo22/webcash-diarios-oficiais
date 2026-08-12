from datetime import datetime

import pytest

from app.adapters.araguaina.diario import AraguainaDiarioAdapter
from app.core.exceptions import SourceStructureChangedError


def test_source_info_uses_single_physical_araguaina_diary() -> None:
    adapter = AraguainaDiarioAdapter()
    info = adapter.get_source_info()

    assert info["id"] == "ARAGUAINA_DIARIO"
    assert info["code"] == "ARAGUAINA_DIARIO"
    assert info["city"] == "Araguaína"
    assert info["state"] == "TO"
    assert info["entity_type"] == "DIARY"


def test_search_remote_reads_real_api_shape_and_filters_requested_period(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    payload = {
        "geral": [],
        "diarios": [
            {
                "id": 6634,
                "edicao": "3569",
                "data": "2026-08-10",
                "tipo_edicao_id": 1,
                "url": "araguaina.to.gov.br/diarios/2026/3569/edicao-n-3569-de-10-08-2026.pdf",
                "visualizacoes": 337,
            },
            {
                "id": 6633,
                "edicao": "3568",
                "data": "2026-08-07",
                "tipo_edicao_id": 1,
                "url": "araguaina.to.gov.br/diarios/2026/3568/edicao-n-3568-de-07-08-2026.pdf",
                "visualizacoes": 175,
            },
        ],
    }
    monkeypatch.setattr(adapter, "_request_json", lambda url: payload)

    results = adapter.search_remote("SERVIDOR TESTE", "2026-08-10", "2026-08-10")

    assert len(results) == 1
    assert results[0]["edition_number"] == "3569"
    assert results[0]["publication_date"] == datetime(2026, 8, 10)
    assert results[0]["file_url"] == (
        "https://api-araguaina.barcodigital.com.br/arquivo/"
        "araguaina.to.gov.br/diarios/2026/3569/edicao-n-3569-de-10-08-2026.pdf"
    )
    assert results[0]["edition_id"] == results[0]["file_url"]
    assert results[0]["source_record_id"] == "6634"
    assert results[0]["original_url"] == (
        "https://diariooficial.araguaina.to.gov.br/diario-oficial/visualizar/3569?id=6634"
    )


def test_search_remote_keeps_compatibility_with_nested_pdf_url(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    payload = {
        "diarios": [
            {
                "id": "abc",
                "numero_edicao": "3557",
                "created_at": "2026-07-23T14:30:00Z",
                "pdf": {
                    "url": "https://diariooficial.araguaina.to.gov.br/Arquivo/DiarioOficial/pdf/2706.pdf"
                },
            }
        ]
    }
    monkeypatch.setattr(adapter, "_request_json", lambda url: payload)

    results = adapter.search_remote("teste", "2026-07-23", "2026-07-23")

    assert len(results) == 1
    assert results[0]["edition_number"] == "3557"
    assert results[0]["edition_id"] == (
        "https://diariooficial.araguaina.to.gov.br/Arquivo/DiarioOficial/pdf/2706.pdf"
    )


def test_search_remote_rejects_changed_api_structure(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    monkeypatch.setattr(adapter, "_request_json", lambda url: {"resultados": []})

    with pytest.raises(SourceStructureChangedError, match="sem bloco 'diarios'"):
        adapter.search_remote("teste", "01/01/2026", "02/01/2026")


def test_search_remote_ignores_diary_without_provable_pdf() -> None:
    adapter = AraguainaDiarioAdapter()
    parsed = adapter._parse_diario_item(
        {
            "id": 1,
            "edicao": 3557,
            "data": "2026-07-23",
            "titulo": "Diário Oficial",
        }
    )
    assert parsed is None


def test_download_edition_uses_storage_url_from_frontend(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    official_url = (
        "https://api-araguaina.barcodigital.com.br/arquivo/"
        "araguaina.to.gov.br/diarios/2026/3569/edicao-n-3569-de-10-08-2026.pdf"
    )
    monkeypatch.setattr(adapter, "_download_pdf", lambda url: b"%PDF-real" if url == official_url else b"")

    assert adapter.download_edition(official_url) == b"%PDF-real"

    with pytest.raises(ValueError, match="Invalid Araguaína diary PDF URL"):
        adapter.download_edition("https://example.com/3569.pdf")


def test_list_editions_uses_official_calendar_and_filters_requested_day(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    payload = {
        "2026-08-05": [
            {
                "id": 6631,
                "edicao": "3566",
                "data": "2026-08-05",
                "tipo_edicao_id": 1,
                "url": "araguaina.to.gov.br/diarios/2026/3566/edicao-n-3566-de-05-08-2026.pdf",
            }
        ],
        "2026-08-07": [
            {
                "id": 6633,
                "edicao": "3568",
                "data": "2026-08-07",
                "tipo_edicao_id": 1,
                "url": "araguaina.to.gov.br/diarios/2026/3568/edicao-n-3568-de-07-08-2026.pdf",
            }
        ],
    }
    requested_urls: list[str] = []

    def fake_request(url: str):
        requested_urls.append(url)
        return payload

    monkeypatch.setattr(adapter, "_request_json", fake_request)

    results = adapter.list_editions("2026-08-05", "2026-08-05")

    assert len(results) == 1
    assert results[0]["edition_number"] == "3566"
    assert results[0]["publication_date"] == datetime(2026, 8, 5)
    assert results[0]["source_record_id"] == "6631"
    assert results[0]["file_url"] == (
        "https://api-araguaina.barcodigital.com.br/arquivo/"
        "araguaina.to.gov.br/diarios/2026/3566/edicao-n-3566-de-05-08-2026.pdf"
    )
    assert requested_urls == [
        "https://api-araguaina.barcodigital.com.br/api/publico/diario/calendario?mes=08&ano=2026"
    ]


def test_list_editions_uses_calendar_date_when_item_omits_date(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    payload = {
        "2026-08-05": [
            {
                "id": 6631,
                "edicao": "3566",
                "url": "araguaina.to.gov.br/diarios/2026/3566/edicao-n-3566-de-05-08-2026.pdf",
            }
        ]
    }
    monkeypatch.setattr(adapter, "_request_json", lambda url: payload)

    results = adapter.list_editions("05/08/2026", "05/08/2026")

    assert len(results) == 1
    assert results[0]["publication_date"] == datetime(2026, 8, 5)


def test_list_editions_crosses_months_and_deduplicates(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    august = {
        "2026-08-31": [
            {
                "id": 7000,
                "edicao": "3600",
                "data": "2026-08-31",
                "url": "araguaina.to.gov.br/diarios/2026/3600/edicao-3600.pdf",
            }
        ]
    }
    september = {
        "2026-09-01": [
            {
                "id": 7001,
                "edicao": "3601",
                "data": "2026-09-01",
                "url": "araguaina.to.gov.br/diarios/2026/3601/edicao-3601.pdf",
            }
        ]
    }

    monkeypatch.setattr(
        adapter,
        "_request_json",
        lambda url: august if "mes=08" in url else september,
    )

    results = adapter.list_editions("2026-08-31", "2026-09-01")

    assert [item["edition_number"] for item in results] == ["3600", "3601"]


def test_list_editions_accepts_empty_calendar_list(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    monkeypatch.setattr(adapter, "_request_json", lambda url: [])

    assert adapter.list_editions("2026-08-05", "2026-08-05") == []


def test_list_editions_rejects_changed_calendar_structure(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    monkeypatch.setattr(adapter, "_request_json", lambda url: {"data": []})

    with pytest.raises(SourceStructureChangedError, match="chave de data inválida"):
        adapter.list_editions("2026-08-05", "2026-08-05")


def test_health_accepts_search_response_with_diarios(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    monkeypatch.setattr(adapter, "_request_json", lambda url: {"diarios": []})

    health = adapter.get_health()

    assert health["status"] == "OK"
    assert health["structure_valid"] is True
    assert health["tls_verification"] == "system_trust_store"
