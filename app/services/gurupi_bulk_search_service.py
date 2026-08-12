from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Callable, Iterable

from app.adapters.gurupi.diario import GurupiDiarioAdapter
from app.adapters.registry import category_allowed_for_scope
from app.parsers.pdf_parser import PDFParser
from app.services.classification_service import ClassificationService
from app.services.found_name_extractor import extract_found_name
from app.services.name_matching_service import NameMatchingService
from app.utils.names import normalize_name


SCOPE_CODE = "GURUPI_PREF"

_EFFECT_PRIORITY = {
    "UNKNOWN": 0,
    "INFORMATIONAL": 1,
    "REQUESTED": 2,
    "GRANTED": 2,
    "EXTENDED": 2,
    "MODIFIED": 2,
    "ENDED": 2,
    "REVOKED": 3,
    "CANCELLED": 3,
    "DENIED": 3,
}


@dataclass
class BulkSearchEvent:
    name: str
    found_name: str
    match_type: str
    similarity: float
    category: str
    act_effect: str
    publication_date: str
    edition_number: str
    publication_id: str
    page: str
    excerpt: str
    original_url: str


@dataclass
class BulkSearchError:
    publication_id: str
    edition_number: str
    publication_date: str
    error_type: str
    error_message: str


class GurupiPrefBulkSearchService:
    """Pesquisa muitos servidores no Diário de Gurupi com um único scan por edição.

    O portal atual de Gurupi usa Livewire para busca textual. Para não depender de
    um contrato JS instável e para evitar falsos negativos em janelas longas, o
    modo batch lista as edições pela data, baixa cada PDF uma vez e testa todos os
    nomes contra o mesmo texto extraído.
    """

    def __init__(
        self,
        adapter: GurupiDiarioAdapter | None = None,
        pdf_parser: PDFParser | None = None,
    ) -> None:
        self._adapter = adapter or GurupiDiarioAdapter()
        self._pdf_parser = pdf_parser or PDFParser()
        self._classification = ClassificationService()
        self._name_matching = NameMatchingService()

    def run(
        self,
        *,
        names: Iterable[str],
        start_date: date | datetime | str,
        end_date: date | datetime | str,
        skip_publication_ids: set[str] | None = None,
        progress_callback: Callable[[dict[str, object]], None] | None = None,
    ) -> dict[str, object]:
        clean_names = self._dedupe_names(names)
        if not clean_names:
            raise ValueError("At least one name is required")

        start = self._parse_date(start_date)
        end = self._parse_date(end_date)
        if end.date() < start.date():
            raise ValueError("start_date must not be after end_date")

        raw_editions = self._adapter.list_editions(
            start.strftime("%d/%m/%Y"),
            end.strftime("%d/%m/%Y"),
        )
        skip_ids = {str(item).strip() for item in (skip_publication_ids or set()) if str(item).strip()}

        normalized_names = {name: normalize_name(name) for name in clean_names}
        events: dict[tuple[str, str, str], BulkSearchEvent] = {}
        errors: list[BulkSearchError] = []
        processed_publication_ids: list[str] = []

        total_editions = len(raw_editions)
        for edition_index, raw in enumerate(raw_editions, start=1):
            metadata = self._adapter.normalize_metadata(raw)
            publication_id = str(metadata.get("edition_id") or "").strip()
            edition_number = str(metadata.get("edition_number") or "").strip()
            publication_date = self._date_text(metadata.get("publication_date"))
            original_url = str(metadata.get("original_url") or "")

            if not publication_id:
                errors.append(
                    BulkSearchError(
                        publication_id="",
                        edition_number=edition_number,
                        publication_date=publication_date,
                        error_type="SOURCE_STRUCTURE_CHANGED",
                        error_message="Edição de Gurupi sem publication_id",
                    )
                )
                continue

            if publication_id in skip_ids:
                self._emit_progress(
                    progress_callback,
                    edition_index=edition_index,
                    total_editions=total_editions,
                    publication_id=publication_id,
                    edition_number=edition_number,
                    publication_date=publication_date,
                    status="SKIPPED_CHECKPOINT",
                    events=len(events),
                    errors=len(errors),
                )
                continue

            try:
                pdf_bytes = self._adapter.download_edition(publication_id)
                pages = self._pdf_parser.extract_pages(pdf_bytes)
                if not any(str(page.get("text") or "").strip() for page in pages):
                    raise ValueError("OCR_REQUIRED")

                for page in pages:
                    page_text = str(page.get("text") or "")
                    if not page_text.strip():
                        continue
                    normalized_page = normalize_name(page_text)
                    page_number = str(page.get("page") or "")

                    for name in clean_names:
                        normalized_person = normalized_names[name]
                        if not normalized_person or normalized_person not in normalized_page:
                            continue

                        excerpt = self._find_excerpt(page_text, normalized_person)
                        if not excerpt:
                            continue

                        category, act_effect = self._classification.classify_with_effect(excerpt)
                        if not self._classification.is_relevant(category):
                            continue
                        if not category_allowed_for_scope(SCOPE_CODE, category):
                            continue

                        found_name = extract_found_name(excerpt, name)
                        match_type, similarity = self._name_matching.match(name, found_name)
                        if match_type == "NO_MATCH":
                            found_name = name
                            match_type = "NORMALIZED"
                            similarity = 1.0

                        candidate = BulkSearchEvent(
                            name=name,
                            found_name=found_name,
                            match_type=match_type,
                            similarity=float(similarity),
                            category=category,
                            act_effect=act_effect,
                            publication_date=publication_date,
                            edition_number=edition_number,
                            publication_id=publication_id,
                            page=page_number,
                            excerpt=excerpt,
                            original_url=original_url,
                        )
                        key = (normalized_person, publication_id, category)
                        current = events.get(key)
                        if current is None or self._is_better_event(candidate, current):
                            events[key] = candidate

                processed_publication_ids.append(publication_id)
                self._emit_progress(
                    progress_callback,
                    edition_index=edition_index,
                    total_editions=total_editions,
                    publication_id=publication_id,
                    edition_number=edition_number,
                    publication_date=publication_date,
                    status="COMPLETED",
                    events=len(events),
                    errors=len(errors),
                )
            except Exception as exc:
                errors.append(
                    BulkSearchError(
                        publication_id=publication_id,
                        edition_number=edition_number,
                        publication_date=publication_date,
                        error_type=self._classify_error(exc),
                        error_message=str(exc),
                    )
                )
                self._emit_progress(
                    progress_callback,
                    edition_index=edition_index,
                    total_editions=total_editions,
                    publication_id=publication_id,
                    edition_number=edition_number,
                    publication_date=publication_date,
                    status="ERROR",
                    events=len(events),
                    errors=len(errors),
                )

        ordered_events = sorted(
            events.values(),
            key=lambda item: (item.name, item.publication_date, item.edition_number, item.category),
        )
        names_with_events = {normalize_name(item.name) for item in ordered_events}
        no_event_names = [name for name in clean_names if normalize_name(name) not in names_with_events]

        if errors and processed_publication_ids:
            status = "PARTIAL"
        elif errors and not processed_publication_ids:
            status = "FAILED"
        else:
            status = "COMPLETED"

        return {
            "scope": SCOPE_CODE,
            "status": status,
            "start_date": start.date().isoformat(),
            "end_date": end.date().isoformat(),
            "total_names": len(clean_names),
            "total_editions": total_editions,
            "processed_editions": len(processed_publication_ids),
            "skipped_checkpoint_editions": len(skip_ids.intersection({str(item.get('edition_id') or '') for item in raw_editions})),
            "total_events": len(ordered_events),
            "names_with_events": len(names_with_events),
            "names_without_events": len(no_event_names),
            "processed_publication_ids": processed_publication_ids,
            "events": [asdict(item) for item in ordered_events],
            "no_event_names": no_event_names,
            "errors": [asdict(item) for item in errors],
        }

    @staticmethod
    def _dedupe_names(names: Iterable[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for raw_name in names:
            name = " ".join(str(raw_name or "").split()).strip()
            normalized = normalize_name(name)
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            result.append(name)
        return result

    @staticmethod
    def _find_excerpt(page_text: str, normalized_person: str) -> str | None:
        lines = [" ".join(line.split()) for line in page_text.splitlines() if line.strip()]
        for index in range(len(lines)):
            start = max(0, index - 8)
            end = min(len(lines), index + 10)
            block = "\n".join(lines[start:end])
            if normalized_person in normalize_name(block):
                return block[:3500]
        return None

    @staticmethod
    def _is_better_event(candidate: BulkSearchEvent, current: BulkSearchEvent) -> bool:
        candidate_priority = _EFFECT_PRIORITY.get(candidate.act_effect, 0)
        current_priority = _EFFECT_PRIORITY.get(current.act_effect, 0)
        if candidate_priority != current_priority:
            return candidate_priority > current_priority
        if candidate.similarity != current.similarity:
            return candidate.similarity > current.similarity
        return len(candidate.excerpt) > len(current.excerpt)

    @staticmethod
    def _parse_date(value: date | datetime | str) -> datetime:
        if isinstance(value, datetime):
            return value
        if isinstance(value, date):
            return datetime(value.year, value.month, value.day)
        text = str(value).strip()
        for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(text, fmt)
            except ValueError:
                continue
        raise ValueError(f"Invalid date value: {value}")

    @staticmethod
    def _date_text(value: object) -> str:
        if isinstance(value, datetime):
            return value.date().isoformat()
        if isinstance(value, date):
            return value.isoformat()
        return str(value or "")

    @staticmethod
    def _classify_error(exc: Exception) -> str:
        if str(exc) == "OCR_REQUIRED":
            return "OCR_REQUIRED"
        return type(exc).__name__.upper()

    @staticmethod
    def _emit_progress(
        callback: Callable[[dict[str, object]], None] | None,
        **payload: object,
    ) -> None:
        if callback is not None:
            callback(payload)
