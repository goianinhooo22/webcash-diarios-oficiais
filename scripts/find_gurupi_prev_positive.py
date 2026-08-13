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


DEFAULT_START = "2025-01-01"
DEFAULT_END = "2026-08-12"
PREV_TERMS = (
    "GURUPIPREV",
    "GURUPI PREV",
    "INSTITUTO DE PREVIDENCIA",
    "APOSENTADORIA",
    "APOSENTAR",
    "APOSENTADO",
    "APOSENTADA",
    "PENSAO",
    "PENSIONISTA",
    "PENSAO POR MORTE",
    "BENEFICIO PREVIDENCIARIO",
    "PROVA DE VIDA",
    "RECADASTRAMENTO",
    "CENSO CADASTRAL",
    "SUSPENSAO",
    "BLOQUEIO",
    "CESSACAO",
    "EXTINCAO",
    "CANCELAMENTO",
    "ANULACAO",
    "REVERSAO",
    "RENUNCIA",
    "RESTABELECIMENTO",
    "REESTABELECIMENTO",
    "REATIVACAO",
    "REVISAO",
    "RETIFICACAO",
    "REAJUSTE",
    "TRANSFORMACAO",
    "PERDA DA QUALIDADE DE DEPENDENTE",
    "OBITO DE PENSIONISTA",
    "FALECIMENTO DE PENSIONISTA",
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


def _candidate_snippets(page_text: str) -> list[str]:
    lines = [" ".join(line.split()) for line in page_text.splitlines() if line.strip()]
    ranges: list[tuple[int, int]] = []

    for index, line in enumerate(lines):
        normalized = normalize_text(line)
        if not any(term in normalized for term in PREV_TERMS):
            continue
        start = max(0, index - 6)
        end = min(len(lines), index + 14)
        if ranges and start <= ranges[-1][1]:
            previous_start, previous_end = ranges[-1]
            ranges[-1] = (previous_start, max(previous_end, end))
        else:
            ranges.append((start, end))

    return [_redact("\n".join(lines[start:end])[:3500]) for start, end in ranges]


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

    print("TARGET_SCOPE: GURUPI_PREV")
    print("PHYSICAL_SOURCE_UNDER_TEST: GURUPI_DIARIO")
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

    previdenciary_hits = 0
    contextual_hits = 0

    for edition_index, raw in enumerate(editions, start=1):
        metadata = adapter.normalize_metadata(raw)
        publication_id = str(metadata.get("edition_id") or "")
        edition_number = str(metadata.get("edition_number") or "")
        publication_date = metadata.get("publication_date")

        try:
            pdf_bytes = adapter.download_edition(publication_id)
            pages = parser.extract_pages(pdf_bytes)
        except Exception as exc:
            print(
                f"EDITION_ERROR: publication_id={publication_id} "
                f"edition={edition_number} error={type(exc).__name__}: {exc}"
            )
            continue

        for page in pages:
            page_text = str(page.get("text") or "")
            if not page_text.strip():
                continue

            for snippet in _candidate_snippets(page_text):
                category, act_effect = classifier.classify_with_effect(snippet)
                is_prev_event = category_allowed_for_scope("GURUPI_PREV", category)
                contains_institute = any(
                    term in normalize_text(snippet)
                    for term in (
                        "GURUPIPREV",
                        "GURUPI PREV",
                        "INSTITUTO DE PREVIDENCIA",
                    )
                )

                if not is_prev_event and not contains_institute:
                    continue

                contextual_hits += 1
                if is_prev_event:
                    previdenciary_hits += 1

                print(f"HIT_{contextual_hits}_BEGIN")
                print(f"PUBLICATION_ID: {publication_id}")
                print(f"EDITION_NUMBER: {edition_number}")
                print(f"PUBLICATION_DATE: {publication_date}")
                print(f"PAGE: {page.get('page')}")
                print(f"CATEGORY: {category}")
                print(f"ACT_EFFECT: {act_effect}")
                print(f"PREVIDENCIARY_EVENT: {is_prev_event}")
                print(f"MENTIONS_GURUPIPREV_OR_INSTITUTE: {contains_institute}")
                print(f"ORIGINAL_URL: {metadata.get('original_url')}")
                print("SNIPPET_BEGIN")
                print(snippet)
                print("SNIPPET_END")
                print(f"HIT_{contextual_hits}_END")

                if previdenciary_hits >= 3:
                    print(f"PREVIDENCIARY_HITS: {previdenciary_hits}")
                    print(f"CONTEXTUAL_HITS: {contextual_hits}")
                    print("RESULT: GURUPI_PREV_REAL_CANDIDATES_FOUND")
                    return 0

        if edition_index % 25 == 0:
            print(
                f"PROGRESS: {edition_index}/{len(editions)} editions; "
                f"prev_hits={previdenciary_hits}; contextual_hits={contextual_hits}"
            )

    print(f"PREVIDENCIARY_HITS: {previdenciary_hits}")
    print(f"CONTEXTUAL_HITS: {contextual_hits}")
    if previdenciary_hits:
        print("RESULT: GURUPI_PREV_REAL_CANDIDATES_FOUND")
        return 0

    print("RESULT: NO_GURUPI_PREV_RELEVANT_EVENT_CONFIRMED_IN_PERIOD")
    return 3


if __name__ == "__main__":
    raise SystemExit(main())
