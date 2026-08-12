from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.gurupi.diario import GurupiDiarioAdapter
from app.adapters.registry import category_allowed_for_scope
from app.parsers.pdf_parser import PDFParser
from app.services.candidate_discovery import discover_candidates
from app.services.classification_service import ClassificationService
from app.utils.names import normalize_name


DEFAULT_NAME = "VILMA TEREZINHA BERNARDES DE FREITAS GOMES"
DEFAULT_START = "2026-08-07"
DEFAULT_END = "2026-08-07"
SCOPE_CODE = "GURUPI_PREF"


def _parse_cli_date(value: str) -> datetime:
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"Invalid CLI date: {value}")


def _find_excerpt(page_text: str, person_name: str) -> str | None:
    normalized_person = normalize_name(person_name)
    lines = [" ".join(line.split()) for line in page_text.splitlines() if line.strip()]
    for index in range(len(lines)):
        start = max(0, index - 8)
        end = min(len(lines), index + 12)
        block = "\n".join(lines[start:end])
        if normalized_person in normalize_name(block):
            return block[:3200]
    return None


def main() -> int:
    name = sys.argv[1].strip() if len(sys.argv) > 1 else DEFAULT_NAME
    start_date = sys.argv[2].strip() if len(sys.argv) > 2 else DEFAULT_START
    end_date = sys.argv[3].strip() if len(sys.argv) > 3 else DEFAULT_END

    adapter = GurupiDiarioAdapter()
    parser = PDFParser()
    classifier = ClassificationService()

    print(f"NAME: {name}")
    print(f"PERIOD: {start_date} .. {end_date}")
    print(f"SCOPE: {SCOPE_CODE}")

    try:
        start_dt = _parse_cli_date(start_date)
        end_dt = _parse_cli_date(end_date)
        candidates = discover_candidates(adapter, name, start_dt, end_dt)
    except Exception as exc:
        print("DISCOVERY_STATUS: ERROR")
        print(f"ERROR_TYPE: {type(exc).__name__}")
        print(f"ERROR: {exc}")
        return 1

    print("DISCOVERY_STATUS: OK")
    print(f"CANDIDATES: {len(candidates)}")
    if not candidates:
        print("RESULT: NO_CANDIDATE_FOR_KNOWN_POSITIVE")
        return 2

    scanned = 0
    found = False

    for index, candidate in enumerate(candidates, start=1):
        scanned += 1
        metadata = adapter.normalize_metadata(candidate)
        edition_id = str(metadata.get("edition_id") or "")
        print(f"CANDIDATE_{index}_EDITION: {metadata.get('edition_number')}")
        print(f"CANDIDATE_{index}_DATE: {metadata.get('publication_date')}")
        print(f"CANDIDATE_{index}_PUBLICATION_ID: {edition_id}")
        print(f"CANDIDATE_{index}_URL: {metadata.get('original_url')}")

        try:
            pdf_bytes = adapter.download_edition(edition_id)
            pages = parser.extract_pages(pdf_bytes)
        except Exception as exc:
            print(f"CANDIDATE_{index}_DOWNLOAD_OR_PARSE: ERROR")
            print(f"ERROR_TYPE: {type(exc).__name__}")
            print(f"ERROR: {exc}")
            continue

        print(f"CANDIDATE_{index}_PDF_BYTES: {len(pdf_bytes)}")
        print(f"CANDIDATE_{index}_PAGES: {len(pages)}")

        for page in pages:
            page_text = str(page.get("text") or "")
            excerpt = _find_excerpt(page_text, name)
            if not excerpt:
                continue

            category, act_effect = classifier.classify_with_effect(excerpt)
            allowed = category_allowed_for_scope(SCOPE_CODE, category)
            print(f"FOUND_PAGE: {page.get('page')}")
            print(f"CATEGORY: {category}")
            print(f"ACT_EFFECT: {act_effect}")
            print(f"ALLOWED_FOR_{SCOPE_CODE}: {allowed}")
            print("EXCERPT_BEGIN")
            print(excerpt)
            print("EXCERPT_END")
            found = allowed and classifier.is_relevant(category)
            break

        if found:
            break

    print(f"CANDIDATES_SCANNED: {scanned}")

    if not found:
        print("RESULT: CANDIDATE_FOUND_BUT_NO_ALLOWED_RELEVANT_EVENT")
        return 3

    print("RESULT: END_TO_END_POSITIVE_CONFIRMED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
