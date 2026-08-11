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


def test_list_editions_fails_explicitly_until_period_contract_is_validated() -> None:
    adapter = AraguainaDiarioAdapter()

    with pytest.raises(SourceStructureChangedError, match="listar todas as edições por período"):
        adapter.list_editions("01/01/2026", "31/01/2026")


def test_health_accepts_search_response_with_diarios(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()
    monkeypatch.setattr(adapter, "_request_json", lambda url: {"diarios": []})

    health = adapter.get_health()

    assert health["status"] == "OK"
    assert health["structure_valid"] is True
    assert health["tls_verification"] == "system_trust_store"
