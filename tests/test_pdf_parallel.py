from pathlib import Path

import pymupdf

from app.services.edition_content_cache import EditionContentCache
from app.services.edition_text_index import EditionTextIndex
from app.services.search_service import SearchService


def test_real_search_separates_parallel_downloads_from_pdf_processes(
    monkeypatch,
    tmp_path: Path,
) -> None:
    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "MARIA TESTE")
    pdf_bytes = document.tobytes()
    document.close()

    class FakeAdapter:
        def normalize_metadata(self, raw):
            return dict(raw)

        def download_edition(self, _edition_id: str):
            return pdf_bytes

    monkeypatch.setattr(
        "app.services.search_service.get_adapter",
        lambda _code: FakeAdapter(),
    )
    cache = EditionContentCache(root=tmp_path / "cache")
    service = SearchService(
        edition_cache=cache,
        text_index=EditionTextIndex(enabled=False),
    )
    try:
        errors = service._prefetch_candidate_batch(
            source_code="TOCANTINS_SECAD",
            physical_source_id="TOCANTINS_DOE",
            candidates=[{"edition_id": "1"}, {"edition_id": "2"}],
        )
    finally:
        service.close()

    assert errors == {}
    assert cache.get("TOCANTINS_DOE", "1")[0][0]["text"].strip() == "MARIA TESTE"
    assert cache.get("TOCANTINS_DOE", "2")[0][0]["text"].strip() == "MARIA TESTE"
