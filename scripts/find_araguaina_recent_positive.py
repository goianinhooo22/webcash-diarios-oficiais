from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.araguaina.diario import AraguainaDiarioAdapter
from app.adapters.registry import category_allowed_for_scope
from app.parsers.pdf_parser import PDFParser
from app.services.classification_service import ClassificationService


START_DATE = "2026-01-01"
END_DATE = "2026-08-11"
SEARCH_TERMS = ("EXONERAR", "EXONERAÇÃO", "EXONERADO")
MAX_DOWNLOADS = 10


def _event_excerpt(text: str) -> str | None:
    lines = [" ".join(line.split()) for line in text.splitlines() if line.strip()]
    for index, line in enumerate(lines):
        if "EXONER" not in line.upper():
            continue
        start = max(0, index - 5)
        end = min(len(lines), index + 10)
        return "\n".join(lines[start:end])[:3000]
    return None


def _probable_names(excerpt: str) -> list[str]:
    candidates: list[str] = []
    cleaned = " ".join(excerpt.split())
    patterns = (
        r"EXONERAR\s*,?\s*(?:A PEDIDO\s*,?\s*)?([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][A-ZÁÀÂÃÉÊÍÓÔÕÚÇ\s]{5,100}?)(?=\s+(?:DO|DA|DE|NO|NA)\s+(?:CARGO|FUNÇÃO|FUNCAO|EXERCÍCIO|EXERCICIO)|[,;.])",
        r"EXONERA(?:DO|DA)?\s+(?:A PEDIDO\s*,?\s*)?([A-ZÁÀÂÃÉÊÍÓÔÕÚÇ][A-ZÁÀÂÃÉÊÍÓÔÕÚÇ\s]{5,100}?)(?=[,;.])",
    )
    for pattern in patterns:
        for match in re.finditer(pattern, cleaned):
            name = " ".join(match.group(1).split()).strip(" ,.;-")
            if 2 <= len(name.split()) <= 8 and name not in candidates:
                candidates.append(name)
    return candidates[:5]


def main() -> int:
    adapter = AraguainaDiarioAdapter()
    parser = PDFParser()
    classifier = ClassificationService()

    print(f"PERIOD: {START_DATE} .. {END_DATE}")

    candidates_by_pdf: dict[str, dict[str, object]] = {}
    for term in SEARCH_TERMS:
        print(f"SEARCH_TERM: {term}")
        try:
            found = adapter.search_remote(term, START_DATE, END_DATE)
        except Exception as exc:
            print(f"SEARCH_ERROR: {type(exc).__name__}: {exc}")
            continue
        print(f"SEARCH_CANDIDATES: {len(found)}")
        for item in found:
            key = str(item.get("edition_id") or "")
            if key:
                candidates_by_pdf.setdefault(key, item)
        if candidates_by_pdf:
            break

    candidates = list(candidates_by_pdf.values())
    print(f"UNIQUE_CANDIDATES: {len(candidates)}")
    if not candidates:
        print("RESULT: NO_RECENT_EXONERATION_CANDIDATE")
        return 2

    downloads = 0
    for index, candidate in enumerate(candidates, start=1):
        if downloads >= MAX_DOWNLOADS:
            break
        metadata = adapter.normalize_metadata(candidate)
        edition_id = str(metadata.get("edition_id") or "")
        print(f"CANDIDATE_{index}: edition={metadata.get('edition_number')} date={metadata.get('publication_date')}")
        print(f"PDF: {metadata.get('file_url')}")

        try:
            pdf_bytes = adapter.download_edition(edition_id)
            downloads += 1
            pages = parser.extract_pages(pdf_bytes)
        except Exception as exc:
            print(f"DOWNLOAD_OR_PARSE_ERROR: {type(exc).__name__}: {exc}")
            continue

        print(f"PDF_BYTES: {len(pdf_bytes)}")
        print(f"PAGES: {len(pages)}")

        for page in pages:
            excerpt = _event_excerpt(str(page.get("text") or ""))
            if not excerpt:
                continue
            category, act_effect = classifier.classify_with_effect(excerpt)
            if category != "EXONERATION":
                continue
            if not category_allowed_for_scope("ARAGUAINA_PREF", category):
                continue

            names = _probable_names(excerpt)
            print(f"FOUND_EDITION: {metadata.get('edition_number')}")
            print(f"FOUND_DATE: {metadata.get('publication_date')}")
            print(f"FOUND_PAGE: {page.get('page')}")
            print(f"CATEGORY: {category}")
            print(f"ACT_EFFECT: {act_effect}")
            print(f"PROBABLE_NAMES: {names}")
            print("EXCERPT_BEGIN")
            print(excerpt)
            print("EXCERPT_END")
            print("RESULT: RECENT_POSITIVE_CANDIDATE_FOUND")
            return 0

    print("RESULT: NO_ACCESSIBLE_RECENT_EXONERATION_FOUND")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
