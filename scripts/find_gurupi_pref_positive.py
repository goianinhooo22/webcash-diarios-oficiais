from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.adapters.gurupi.diario import GurupiDiarioAdapter
from app.adapters.registry import category_allowed_for_scope
from app.parsers.pdf_parser import PDFParser
from app.services.classification_service import ClassificationService
from app.utils.text_normalization import normalize_text


DEFAULT_START = "2026-08-01"
DEFAULT_END = "2026-08-11"
SCOPE_CODE = "GURUPI_PREF"
EVENT_TERMS = (
    "EXONERAR",
    "EXONERACAO",
    "DEMITIR",
    "DEMISSAO",
    "VACANCIA",
    "DESLIGAMENTO",
    "DESLIGAR",
    "SUSPENSAO",
    "BLOQUEIO",
    "ABANDONO DE CARGO",
    "FALECIMENTO",
    "OBITO",
    "LICENCA",
    "AFASTAMENTO",
    "CEDER",
    "CESSAO",
    "CEDIDO",
    "CEDIDA",
    "REQUISICAO",
    "REQUISITAR",
    "REQUISITADO",
    "REQUISITADA",
    "DISPENSAR",
    "DISPENSADO",
    "DISPENSADA",
    "DESIGNAR",
    "DESIGNADO",
    "DESIGNADA",
    "EXCLUIR",
    "EXCLUIDO",
    "EXCLUIDA",
)


def _parse_date(value: str) -> datetime:
    text = value.strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    raise ValueError(f"Invalid CLI date: {value}")


def _redact(text: str) -> str:
    text = re.sub(
        r"\b\d{3}[.\s-]?\d{3}[.\s-]?\d{3}[-\s]?\d{2}\b",
        "[CPF_REDACTED]",
        text,
    )
    text = re.sub(
        r"(?i)(CPF\s*(?:n[º°o.]?|:)?\s*)[\dXx.\-\s]{6,}",
        r"\1[REDACTED]",
        text,
    )
    return text


def _event_snippets(page_text: str) -> list[str]:
    lines = [" ".join(line.split()) for line in page_text.splitlines() if line.strip()]
    ranges: list[tuple[int, int]] = []

    for index, line in enumerate(lines):
        normalized = normalize_text(line)
        if not any(term in normalized for term in EVENT_TERMS):
            continue
        start = max(0, index - 4)
        end = min(len(lines), index + 10)
        if ranges and start <= ranges[-1][1]:
            previous_start, previous_end = ranges[-1]
            ranges[-1] = (previous_start, max(previous_end, end))
        else:
            ranges.append((start, end))

    return [_redact("\n".join(lines[start:end])[:3000]) for start, end in ranges]


def main() -> int:
    start_text = sys.argv[1].strip() if len(sys.argv) > 1 else DEFAULT_START
    end_text = sys.argv[2].strip() if len(sys.argv) > 2 else DEFAULT_END

    start = _parse_date(start_text)
    end = _parse_date(end_text)
    if end.date() < start.date():
        print("RESULT: INVALID_PERIOD")
        return 4

    adapter = GurupiDiarioAdapter()
    parser = PDFParser()
    classifier = ClassificationService()

    print(f"SCOPE: {SCOPE_CODE}")
    print(f"PERIOD: {start.date().isoformat()} .. {end.date().isoformat()}")

    try:
        editions = adapter.list_editions(start_text, end_text)
    except Exception as exc:
        print("LIST_STATUS: ERROR")
        print(f"ERROR_TYPE: {type(exc).__name__}")
        print(f"ERROR: {exc}")
        return 1

    print("LIST_STATUS: OK")
    print(f"EDITIONS: {len(editions)}")

    relevant_count = 0
    for edition_index, raw in enumerate(editions, start=1):
        metadata = adapter.normalize_metadata(raw)
        publication_id = str(metadata.get("edition_id") or "")
        print(f"EDITION_{edition_index}_BEGIN")
        print(f"PUBLICATION_ID: {publication_id}")
        print(f"EDITION_NUMBER: {metadata.get('edition_number')}")
        print(f"PUBLICATION_DATE: {metadata.get('publication_date')}")
        print(f"ORIGINAL_URL: {metadata.get('original_url')}")

        try:
            pdf_bytes = adapter.download_edition(publication_id)
            pages = parser.extract_pages(pdf_bytes)
        except Exception as exc:
            print(f"DOWNLOAD_OR_PARSE: ERROR {type(exc).__name__}: {exc}")
            print(f"EDITION_{edition_index}_END")
            continue

        print(f"PDF_BYTES: {len(pdf_bytes)}")
        print(f"PAGES: {len(pages)}")

        edition_hits = 0
        for page in pages:
            page_text = str(page.get("text") or "")
            if not page_text.strip():
                continue
            for snippet in _event_snippets(page_text):
                category, act_effect = classifier.classify_with_effect(snippet)
                if not classifier.is_relevant(category):
                    continue
                allowed = category_allowed_for_scope(SCOPE_CODE, category)
                if not allowed:
                    continue

                edition_hits += 1
                relevant_count += 1
                print(f"HIT_{edition_index}_{edition_hits}_BEGIN")
                print(f"PAGE: {page.get('page')}")
                print(f"CATEGORY: {category}")
                print(f"ACT_EFFECT: {act_effect}")
                print(f"ALLOWED_FOR_{SCOPE_CODE}: {allowed}")
                print("SNIPPET_BEGIN")
                print(snippet)
                print("SNIPPET_END")
                print(f"HIT_{edition_index}_{edition_hits}_END")

                if relevant_count >= 8:
                    print(f"EDITION_{edition_index}_END")
                    print(f"RELEVANT_HITS: {relevant_count}")
                    print("RESULT: GURUPI_PREF_REAL_POSITIVE_CANDIDATES_FOUND")
                    return 0

        print(f"EDITION_HITS: {edition_hits}")
        print(f"EDITION_{edition_index}_END")

    print(f"RELEVANT_HITS: {relevant_count}")
    if relevant_count:
        print("RESULT: GURUPI_PREF_REAL_POSITIVE_CANDIDATES_FOUND")
        return 0

    print("RESULT: NO_RELEVANT_GURUPI_PREF_EVENT_IN_PERIOD")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
