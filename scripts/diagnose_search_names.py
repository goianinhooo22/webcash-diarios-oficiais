from __future__ import annotations

import argparse
from datetime import datetime
import json
from pathlib import Path
import sys


PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.database.repositories.search_repository import SearchRepository
from app.services.edition_content_cache import EditionContentCache
from app.services.edition_text_index import EditionTextIndex
from app.utils.names import normalize_name


def _page_excerpt(text: str, name: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    normalized_name = normalize_name(name)
    for index, line in enumerate(lines):
        if normalized_name in normalize_name(line):
            start = max(0, index - 2)
            end = min(len(lines), index + 3)
            return " | ".join(lines[start:end])[:1200]
    return " ".join(text.split())[:1200]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("search_id")
    parser.add_argument("names", nargs="+")
    parser.add_argument("--physical-source", default="TOCANTINS_DOE")
    parser.add_argument("--all-indexed-dates", action="store_true")
    args = parser.parse_args()

    repository = SearchRepository()
    try:
        search = repository.get_search(args.search_id)
        if search is None:
            raise SystemExit(f"Pesquisa não encontrada: {args.search_id}")
        stored_results = repository.list_results(args.search_id)
        results_by_name = {
            name: [
                {
                    "source": result.source_id,
                    "category": result.category,
                    "effect": result.act_effect,
                    "date": str(result.publication_date),
                    "page": result.page,
                    "excerpt": result.excerpt,
                }
                for result in stored_results
                if normalize_name(result.original_name) == normalize_name(name)
            ]
            for name in args.names
        }
        start_date = search.start_date
        end_date = search.end_date
    finally:
        repository.close()

    index = EditionTextIndex()
    cache = EditionContentCache()
    page_matches = index.find_page_matches(
        source_id=args.physical_source,
        names=args.names,
        start_date=datetime(1900, 1, 1) if args.all_indexed_dates else start_date,
        end_date=datetime(2100, 12, 31) if args.all_indexed_dates else end_date,
    )

    diagnostic: dict[str, object] = {}
    for name in args.names:
        normalized_name = normalize_name(name)
        edition_matches = page_matches.get(normalized_name, {})
        pages: list[dict[str, object]] = []
        for edition_id, page_numbers in edition_matches.items():
            cached = cache.get(args.physical_source, edition_id)
            cached_pages = cached[0] if cached else []
            by_number = {int(page["page"]): str(page["text"]) for page in cached_pages}
            for page_number in sorted(page_numbers):
                pages.append(
                    {
                        "edition_id": edition_id,
                        "page": page_number,
                        "excerpt": _page_excerpt(by_number.get(page_number, ""), name),
                    }
                )
        diagnostic[name] = {
            "saved_results": results_by_name[name],
            "indexed_page_matches": pages,
        }

    print(json.dumps(diagnostic, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
