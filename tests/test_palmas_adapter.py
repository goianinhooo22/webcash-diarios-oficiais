from pathlib import Path

from app.adapters.palmas.diario import PalmasAdapter


def test_palmas_adapter_parses_fixture_results() -> None:
    fixture_path = Path(__file__).parent / "fixtures" / "palmas_search_results.html"
    html = fixture_path.read_text(encoding="utf-8")

    adapter = PalmasAdapter()
    results = adapter.list_editions("01/01/2026", "31/07/2026", html_text=html)

    assert len(results) == 2
    assert results[0]["edition_number"] == "4006"
    assert results[0]["publication_date"] == "05/08/2026"
    assert results[0]["edition_id"] == "4238"
