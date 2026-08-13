from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Lock
import time

from app.services.edition_content_cache import EditionContentCache


def test_cache_reuses_extracted_pages_without_calling_loader_again(tmp_path: Path) -> None:
    cache = EditionContentCache(root=tmp_path)
    calls = 0

    def loader():
        nonlocal calls
        calls += 1
        return [{"page": 1, "text": "conteúdo oficial"}], "hash-123"

    first = cache.get_or_create("TOCANTINS_DOE", "123", loader)
    second = cache.get_or_create("TOCANTINS_DOE", "123", loader)

    assert calls == 1
    assert first[:2] == second[:2]
    assert first[2] is False
    assert second[2] is True


def test_cache_prevents_duplicate_downloads_between_simultaneous_searches(tmp_path: Path) -> None:
    cache = EditionContentCache(root=tmp_path)
    calls = 0
    calls_lock = Lock()

    def loader():
        nonlocal calls
        with calls_lock:
            calls += 1
        time.sleep(0.05)
        return [{"page": 1, "text": "mesma edição"}], "hash-shared"

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(
                lambda _index: cache.get_or_create("TOCANTINS_DOE", "456", loader),
                range(2),
            )
        )

    assert calls == 1
    assert sorted(result[2] for result in results) == [False, True]
