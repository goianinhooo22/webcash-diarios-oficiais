from __future__ import annotations

import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.araguaina.diario import AraguainaDiarioAdapter
from app.adapters.registry import category_allowed_for_scope, get_scope
from app.parsers.pdf_parser import PDFParser
from app.services.candidate_discovery import discover_candidates
from app.services.classification_service import ClassificationService
from app.utils.names import normalize_name


DEFAULT_NAME = "ANTONIA JERONIMO DA SILVA"
DEFAULT_START = "2020-03-25"
DEFAULT_END = "2020-03-25"
DEFAULT_SCOPE = "ARAGUAINA_PREF"


def _find_excerpt(page_text: str, person_name: str) -> str | None:
    normalized_person = normalize_name(person_name)
    lines = [" ".join(line.split()) for line in page_text.splitlines() if line.strip()]
    for index in range(len(lines)):
        start = max(0, index - 6)
        end = min(len(lines), index + 8)
        block = "\n".join(lines[start:end])
        if normalized_person in normalize_name(block):
            return block[:2500]
    return None


def _parse_cli_date(value: str) -> datetime:
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"Invalid CLI date: {value}")


def main() -> int:
    name = sys.argv[1].strip() if len(sys.argv) > 1 else DEFAULT_NAME
    start_date = sys.argv[2].strip() if len(sys.argv) > 2 else DEFAULT_START
    end_date = sys.argv[3].strip() if len(sys.argv) > 3 else DEFAULT_END
    scope_code = sys.argv[4].strip().upper() if len(sys.argv) > 4 else DEFAULT_SCOPE

    try:
        scope = get_scope(scope_code)
    except ValueError as exc:
        print(f"SCOPE_ERROR: {exc}")
        return 4

    if scope.physical_source_id != "ARAGUAINA_DIARIO":
        print(f"SCOPE_ERROR: {scope_code} does not use ARAGUAINA_DIARIO")
        return 4

    adapter = AraguainaDiarioAdapter()
    parser = PDFParser()
    classifier = ClassificationService()

    print(f"NAME: {name}")
    print(f"PERIOD: {start_date} .. {end_date}")
    print(f"SCOPE: {scope_code}")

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

    found_any = False
    scanned = 0
    for index, candidate in enumerate(candidates, start=1):
        scanned += 1
        metadata = adapter.normalize_metadata(candidate)
        edition_id = str(metadata.get("edition_id") or "")
        print(f"CANDIDATE_{index}_EDITION: {metadata.get('edition_number')}")
        print(f"CANDIDATE_{index}_DATE: {metadata.get('publication_date')}")
        print(f"CANDIDATE_{index}_PDF: {metadata.get('file_url')}")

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
            allowed = category_allowed_for_scope(scope_code, category)
            print(f"FOUND_PAGE: {page.get('page')}")
            print(f"CATEGORY: {category}")
            print(f"ACT_EFFECT: {act_effect}")
            print(f"ALLOWED_FOR_{scope_code}: {allowed}")
            print("EXCERPT_BEGIN")
            print(excerpt)
            print("EXCERPT_END")
            found_any = True
            break

        if found_any:
            break

    print(f"CANDIDATES_SCANNED: {scanned}")

    if not found_any:
        print("RESULT: CANDIDATE_FOUND_BUT_NAME_NOT_FOUND_IN_PDF")
        return 3

    print("RESULT: END_TO_END_POSITIVE_CONFIRMED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
