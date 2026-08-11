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


def test_search_remote_reads_diarios_and_filters_requested_period(monkeypatch) -> None:
    adapter = AraguainaDiarioAdapter()

    payload = {
        "geral": [],
        "diarios": [
            {
                "id": 900,
                "edicao": 3557,
                "data_publicacao": "23/07/2026",
                "arquivo": "/Arquivo/DiarioOficial/pdf/2706.pdf",
            },
            {
                "id": 901,
                "edicao": 3558,
                "data_publicacao": "24/07/2026",
                "arquivo": "/Arquivo/DiarioOficial/pdf/2707.pdf",
            },
        ],
    }

    monkeypatch.setattr(adapter, "_request_json", lambda url: payload)

    results = adapter.search_remote(
        "SERVIDOR TESTE",
        "23/07/2026",
        "23/07/2026",
    )

    assert len(results) == 1
    assert results[0]["edition_number"] == "3557"
    assert results[0]["edition_id"] == "2706"
    assert results[0]["publication_date"] == datetime(2026, 7, 23)
    assert results[0]["file_url"] == (
        "https://diariooficial.araguaina.to.gov.br/Arquivo/DiarioOficial/pdf/2706.pdf"
    )


def test_search_remote_accepts_iso_timestamp_and_nested_pdf_url(monkeypatch) -> None:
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
    assert results[0]["edition_id"] == "2706"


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
            "data_publicacao": "23/07/2026",
            "titulo": "Diário Oficial",
        }
    )

    assert parsed is None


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
