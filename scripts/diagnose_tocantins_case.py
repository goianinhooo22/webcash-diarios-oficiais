from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.registry import get_adapter
from app.parsers.pdf_parser import PDFParser
from app.services.candidate_discovery import discover_candidates
from app.services.classification_service import ClassificationService
from app.services.search_service import SearchService
from app.utils.names import normalize_name


SOURCE = "TOCANTINS_SECAD"
NAME = "JOSÉ DHONATA DA SILVA"
START = datetime(2026, 4, 16)
END = datetime(2026, 4, 16)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Diagnostica um nome em uma data do DOE Tocantins")
    parser.add_argument("--name", default=NAME)
    parser.add_argument("--start", default=START.date().isoformat())
    parser.add_argument("--end", default=END.date().isoformat())
    parser.add_argument("--source", default=SOURCE)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    source = str(args.source)
    name = str(args.name)
    start = datetime.fromisoformat(str(args.start))
    end = datetime.fromisoformat(str(args.end))
    adapter = get_adapter(source)
    parser = PDFParser()
    classifier = ClassificationService()

    print(f"SOURCE: {source}")
    print(f"NAME: {name}")
    print(f"PERIOD: {start.date()} -> {end.date()}")

    candidates = discover_candidates(adapter, name, start, end)
    print(f"CANDIDATES: {len(candidates)}")
    if not candidates:
        print("DIAGNOSIS: NO_CANDIDATE_EDITION")
        return 2

    normalized_name = normalize_name(name)
    name_tokens = [token for token in normalized_name.split() if len(token) > 1]

    for index, raw in enumerate(candidates, start=1):
        metadata = adapter.normalize_metadata(raw)
        edition_id = str(metadata.get("edition_id") or "")
        print("-")
        print(f"CANDIDATE_{index}_EDITION_NUMBER: {metadata.get('edition_number')}")
        print(f"CANDIDATE_{index}_INTERNAL_ID: {edition_id}")
        print(f"CANDIDATE_{index}_DATE: {metadata.get('publication_date')}")
        print(f"CANDIDATE_{index}_FILE_URL: {metadata.get('file_url')}")

        pdf_bytes = adapter.download_edition(edition_id)
        print(f"CANDIDATE_{index}_PDF_BYTES: {len(pdf_bytes)}")
        pages = parser.extract_pages(pdf_bytes)
        print(f"CANDIDATE_{index}_PAGES: {len(pages)}")

        exact_pages: list[int] = []
        best_token_page: tuple[int, int, str] | None = None

        for page in pages:
            page_number = int(page.get("page") or 0)
            text = str(page.get("text") or "")
            normalized_page = normalize_name(text)

            token_hits = sum(1 for token in name_tokens if token in normalized_page)
            if best_token_page is None or token_hits > best_token_page[1]:
                best_token_page = (page_number, token_hits, text)

            if normalized_name not in normalized_page:
                continue

            exact_pages.append(page_number)
            excerpt = SearchService._find_excerpt(text, normalized_name)
            category, effect = classifier.classify_with_effect(excerpt or "")
            print(f"EXACT_NAME_PAGE: {page_number}")
            print(f"EXCERPT_FOUND: {bool(excerpt)}")
            print(f"CLASSIFICATION: {category}")
            print(f"ACT_EFFECT: {effect}")
            if excerpt:
                print("EXCERPT_BEGIN")
                print(excerpt[:2500])
                print("EXCERPT_END")

        if exact_pages:
            print(f"EXACT_NAME_PAGES: {exact_pages}")
            continue

        print("EXACT_NAME_PAGES: []")
        if best_token_page is not None:
            page_number, token_hits, page_text = best_token_page
            print(f"BEST_TOKEN_PAGE: {page_number}")
            print(f"BEST_TOKEN_HITS: {token_hits}/{len(name_tokens)}")
            if token_hits:
                matching_lines = [
                    " ".join(line.split())
                    for line in page_text.splitlines()
                    if any(token in normalize_name(line) for token in name_tokens)
                ]
                print("TOKEN_LINES_BEGIN")
                for line in matching_lines[:40]:
                    print(line)
                print("TOKEN_LINES_END")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
