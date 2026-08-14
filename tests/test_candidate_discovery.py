from datetime import datetime

from app.services.candidate_discovery import (
    build_name_query_variants,
    discover_candidates,
    list_editions_complete,
)


class FakeAdapter:
    def __init__(self, search_results_by_query=None, dated_editions=None):
        self.search_results_by_query = search_results_by_query or {}
        self.dated_editions = dated_editions or []
        self.search_calls = []
        self.list_calls = []

    def search_remote(self, query, start_date, end_date):
        self.search_calls.append((query, start_date, end_date))
        return self.search_results_by_query.get(query, [])

    def list_editions(self, start_date, end_date):
        self.list_calls.append((start_date, end_date))
        return self.dated_editions


def test_build_name_query_variants_removes_particles_conservatively():
    variants = build_name_query_variants("ANICE DE SOUZA MOURA")
    assert variants[0] == "ANICE DE SOUZA MOURA"
    assert "ANICE SOUZA MOURA" in variants
    assert "ANICE MOURA" in variants


def test_discovery_deduplicates_same_edition_from_multiple_name_variants():
    edition = {"edition_id": "123", "file_url": "https://example.test/123.pdf"}
    adapter = FakeAdapter(
        search_results_by_query={
            "ANICE DE SOUZA MOURA": [edition],
            "ANICE SOUZA MOURA": [edition],
        }
    )

    results = discover_candidates(
        adapter,
        "ANICE DE SOUZA MOURA",
        datetime(2026, 2, 12),
        datetime(2026, 2, 13),
    )

    assert results == [edition]
    assert adapter.list_calls == []


def test_short_window_falls_back_to_date_listing_when_text_index_returns_zero():
    edition = {"edition_id": "456", "file_url": "https://example.test/456.pdf"}
    adapter = FakeAdapter(dated_editions=[edition])

    results = discover_candidates(
        adapter,
        "ANICE DE SOUZA MOURA",
        datetime(2026, 2, 12),
        datetime(2026, 2, 13),
    )

    assert results == [edition]
    assert adapter.list_calls == [("12/02/2026", "13/02/2026")]


def test_large_window_does_not_trigger_synchronous_full_pdf_scan():
    adapter = FakeAdapter(dated_editions=[{"edition_id": "999"}])

    results = discover_candidates(
        adapter,
        "PESSOA TESTE",
        datetime(2025, 1, 1),
        datetime(2026, 8, 11),
    )

    assert results == []
    assert adapter.list_calls == []


def test_complete_edition_listing_splits_long_period_and_deduplicates():
    adapter = FakeAdapter(
        dated_editions=[{"edition_id": "123"}, {"edition_id": "123"}]
    )

    results = list_editions_complete(
        adapter,
        datetime(2026, 3, 13),
        datetime(2026, 5, 2),
        chunk_days=31,
    )

    assert results == [{"edition_id": "123"}]
    assert adapter.list_calls == [
        ("13/03/2026", "12/04/2026"),
        ("13/04/2026", "02/05/2026"),
    ]
