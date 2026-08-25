from datetime import datetime

import pytest

from app.core.exceptions import SourceRangeTooLargeError
from app.services.candidate_discovery import build_name_query_variants, discover_candidates


class FakeAdapter:
    def __init__(self, search_results_by_query=None, dated_editions=None):
        self.search_results_by_query = search_results_by_query or {}
        self.dated_editions = dated_editions or []
        self.search_calls = []
        self.list_calls = []

    def search_remote(self, query, start_date, end_date):
        self.search_calls.append((query, start_date, end_date))
        result = self.search_results_by_query.get(query, [])
        if isinstance(result, Exception):
            raise result
        return result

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


def test_authoritative_portal_stops_after_first_success_and_skips_date_fallback():
    edition = {"edition_id": "123"}
    adapter = FakeAdapter(search_results_by_query={"ANICE DE SOUZA MOURA": [edition]})
    adapter.remote_search_authoritative = True
    adapter.stop_after_first_success = True

    results = discover_candidates(
        adapter,
        "ANICE DE SOUZA MOURA",
        datetime(2026, 2, 12),
        datetime(2026, 2, 13),
    )

    assert results == [edition]
    assert len(adapter.search_calls) == 1
    assert adapter.list_calls == []


def test_discovery_preserves_candidates_when_a_later_variant_fails() -> None:
    edition = {"edition_id": "123"}
    adapter = FakeAdapter(
        search_results_by_query={
            "ANICE DE SOUZA MOURA": [edition],
            "ANICE SOUZA MOURA": RuntimeError("variant unavailable"),
        }
    )

    results = discover_candidates(
        adapter,
        "ANICE DE SOUZA MOURA",
        datetime(2026, 2, 12),
        datetime(2026, 2, 13),
    )

    assert results == [edition]


def test_large_local_only_range_is_reported_as_incomplete() -> None:
    adapter = FakeAdapter()
    adapter.local_fallback_only = True
    adapter.supports_query_variants = False

    with pytest.raises(SourceRangeTooLargeError, match="968 dias"):
        discover_candidates(
            adapter,
            "PESSOA TESTE",
            datetime(2024, 1, 1),
            datetime(2026, 8, 25),
        )

    assert len(adapter.search_calls) == 1
    assert adapter.list_calls == []


def test_authoritative_failure_does_not_fall_back_to_unfiltered_listing() -> None:
    adapter = FakeAdapter(search_results_by_query={"MARIA TESTE": RuntimeError("offline")})
    adapter.remote_search_authoritative = True
    adapter.supports_query_variants = False

    with pytest.raises(RuntimeError, match="offline"):
        discover_candidates(
            adapter,
            "MARIA TESTE",
            datetime(2026, 8, 24),
            datetime(2026, 8, 24),
        )

    assert adapter.list_calls == []


def test_configured_remote_range_limit_fails_before_network_access() -> None:
    adapter = FakeAdapter()
    adapter.max_remote_range_days = 366

    with pytest.raises(SourceRangeTooLargeError, match="968 dias"):
        discover_candidates(
            adapter,
            "MARIA TESTE",
            datetime(2024, 1, 1),
            datetime(2026, 8, 25),
        )

    assert adapter.search_calls == []
