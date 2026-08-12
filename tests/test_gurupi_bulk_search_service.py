from __future__ import annotations

from datetime import datetime

import pytest

from app.services.gurupi_bulk_search_service import GurupiPrefBulkSearchService


class FakeGurupiAdapter:
    def __init__(self) -> None:
        self.downloaded: list[str] = []
        self.list_calls = 0

    def list_editions(self, start_date: str, end_date: str) -> list[dict[str, object]]:
        self.list_calls += 1
        assert start_date == "01/01/2026"
        assert end_date == "12/08/2026"
        return [
            {
                "edition_id": "1001",
                "edition_number": "996",
                "publication_date": datetime(2026, 1, 10),
                "original_url": "https://diariooficial.gurupi.to.gov.br/publicacoes/1001/visualizar",
                "file_url": None,
            },
            {
                "edition_id": "1002",
                "edition_number": "997",
                "publication_date": datetime(2026, 1, 11),
                "original_url": "https://diariooficial.gurupi.to.gov.br/publicacoes/1002/visualizar",
                "file_url": None,
            },
        ]

    def normalize_metadata(self, raw: dict[str, object]) -> dict[str, object]:
        return dict(raw)

    def download_edition(self, publication_id: str) -> bytes:
        self.downloaded.append(publication_id)
        return publication_id.encode("ascii")


class FakePDFParser:
    def extract_pages(self, pdf_bytes: bytes) -> list[dict[str, object]]:
        publication_id = pdf_bytes.decode("ascii")
        if publication_id == "1001":
            return [
                {
                    "page": 1,
                    "text": (
                        "DECRETO MUNICIPAL\n"
                        "Exoneração a pedido da servidora VILMA TEREZINHA BERNARDES DE FREITAS GOMES."
                    ),
                }
            ]
        return [{"page": 1, "text": "Publicação administrativa sem o nome pesquisado."}]


class FakeClassification:
    def classify_with_effect(self, excerpt: str) -> tuple[str, str]:
        return "EXONERATION", "REQUESTED"

    def is_relevant(self, category: str) -> bool:
        return category == "EXONERATION"


class FakeNameMatching:
    def match(self, searched_name: str, candidate_name: str) -> tuple[str, float]:
        if searched_name == candidate_name:
            return "EXACT", 1.0
        return "NO_MATCH", 0.0


def _service(monkeypatch: pytest.MonkeyPatch) -> tuple[GurupiPrefBulkSearchService, FakeGurupiAdapter]:
    adapter = FakeGurupiAdapter()
    service = GurupiPrefBulkSearchService(adapter=adapter, pdf_parser=FakePDFParser())
    service._classification = FakeClassification()
    service._name_matching = FakeNameMatching()
    monkeypatch.setattr(
        "app.services.gurupi_bulk_search_service.extract_found_name",
        lambda excerpt, searched_name: searched_name,
    )
    return service, adapter


def test_bulk_search_lists_period_once_and_downloads_each_edition_once(monkeypatch: pytest.MonkeyPatch) -> None:
    service, adapter = _service(monkeypatch)

    result = service.run(
        names=[
            "VILMA TEREZINHA BERNARDES DE FREITAS GOMES",
            "  VILMA   TEREZINHA BERNARDES DE FREITAS GOMES ",
            "SERVIDOR SEM EVENTO",
        ],
        start_date="2026-01-01",
        end_date="2026-08-12",
    )

    assert adapter.list_calls == 1
    assert adapter.downloaded == ["1001", "1002"]
    assert result["status"] == "COMPLETED"
    assert result["total_names"] == 2
    assert result["total_editions"] == 2
    assert result["processed_editions"] == 2
    assert result["total_events"] == 1
    assert result["names_with_events"] == 1
    assert result["names_without_events"] == 1

    event = result["events"][0]
    assert event["name"] == "VILMA TEREZINHA BERNARDES DE FREITAS GOMES"
    assert event["category"] == "EXONERATION"
    assert event["act_effect"] == "REQUESTED"
    assert event["edition_number"] == "996"
    assert event["publication_id"] == "1001"
    assert result["no_event_names"] == ["SERVIDOR SEM EVENTO"]


def test_bulk_search_is_not_limited_to_31_days(monkeypatch: pytest.MonkeyPatch) -> None:
    service, adapter = _service(monkeypatch)

    result = service.run(
        names=["SERVIDOR SEM EVENTO"],
        start_date="2026-01-01",
        end_date="2026-08-12",
    )

    assert adapter.list_calls == 1
    assert result["total_editions"] == 2
    assert result["status"] == "COMPLETED"


def test_bulk_search_can_skip_checkpointed_publication(monkeypatch: pytest.MonkeyPatch) -> None:
    service, adapter = _service(monkeypatch)

    result = service.run(
        names=["SERVIDOR SEM EVENTO"],
        start_date="2026-01-01",
        end_date="2026-08-12",
        skip_publication_ids={"1001"},
    )

    assert adapter.downloaded == ["1002"]
    assert result["processed_editions"] == 1
    assert result["skipped_checkpoint_editions"] == 1


def test_bulk_search_rejects_empty_names(monkeypatch: pytest.MonkeyPatch) -> None:
    service, _ = _service(monkeypatch)

    with pytest.raises(ValueError, match="At least one name"):
        service.run(names=["  "], start_date="2026-01-01", end_date="2026-08-12")


def test_bulk_search_rejects_inverted_period(monkeypatch: pytest.MonkeyPatch) -> None:
    service, _ = _service(monkeypatch)

    with pytest.raises(ValueError, match="start_date"):
        service.run(
            names=["SERVIDOR TESTE"],
            start_date="2026-08-12",
            end_date="2026-01-01",
        )
