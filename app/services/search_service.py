from datetime import date, datetime
import hashlib
from typing import Any

from app.adapters.registry import get_adapter, get_enabled_adapter_codes
from app.core.exceptions import SourceStructureChangedError
from app.database.repositories.search_repository import SearchRepository
from app.parsers.pdf_parser import PDFParser
from app.services.classification_service import ClassificationService
from app.services.name_matching_service import NameMatchingService
from app.utils.names import normalize_name


class SearchService:
    def __init__(self, repository: Any | None = None) -> None:
        self._repository = repository or SearchRepository()
        self._name_matching = NameMatchingService()
        self._classification = ClassificationService()
        self._pdf_parser = PDFParser()

    def create_search(self, payload: Any, run_processing: bool = False) -> Any:
        names = [name.strip() for name in self._extract_names(payload) if str(name).strip()]
        if not names:
            raise ValueError("At least one name is required")

        sources = self._extract_sources(payload)
        allowed_sources = get_enabled_adapter_codes()
        invalid_sources = [source for source in sources if source not in allowed_sources]
        if invalid_sources:
            raise ValueError(f"Invalid sources: {', '.join(invalid_sources)}")

        start_date = self._parse_date(getattr(payload, "start_date", None))
        end_date = self._parse_date(getattr(payload, "end_date", None))
        if start_date > end_date:
            raise ValueError("start_date must not be after end_date")

        for source_code in sources:
            adapter = get_adapter(source_code)
            self._repository.ensure_source(adapter.get_source_info())

        search = self._repository.create_search(
            names=names,
            start_date=start_date,
            end_date=end_date,
            source_codes=sources,
        )

        if run_processing:
            self._execute_search(search, names, sources, start_date, end_date)

        return self._repository.get_search(search.id)

    def list_searches(self) -> list[Any]:
        return self._repository.list_searches()

    def get_search(self, search_id: str) -> Any:
        return self._repository.get_search(search_id)

    def list_results(self, search_id: str) -> list[Any]:
        return self._repository.list_results(search_id)

    def get_result(self, result_id: str) -> Any:
        return self._repository.get_result(result_id)

    def get_publication(self, publication_id: str) -> Any:
        return self._repository.get_publication(publication_id)

    def review_result(self, result_id: str, review_status: str) -> Any:
        return self._repository.review_result(result_id, review_status)

    def get_person_timeline(self, person_id: str) -> list[dict[str, Any]]:
        return self._repository.get_person_timeline(person_id)

    def _extract_names(self, payload: Any) -> list[str]:
        if payload is None:
            return []

        if isinstance(payload, dict):
            if payload.get("persons"):
                return [self._extract_name(person) for person in payload["persons"]]
            if payload.get("names"):
                return [str(name) for name in payload["names"]]
            return []

        if hasattr(payload, "model_dump"):
            return self._extract_names(payload.model_dump())

        persons = getattr(payload, "persons", None)
        if persons:
            return [self._extract_name(person) for person in persons]

        names = getattr(payload, "names", None)
        if names:
            return [str(name) for name in names]

        return []

    def _extract_sources(self, payload: Any) -> list[str]:
        if payload is None:
            return get_enabled_adapter_codes()

        if isinstance(payload, dict):
            if payload.get("sources"):
                return [str(source) for source in payload["sources"]]
            return get_enabled_adapter_codes()

        if hasattr(payload, "model_dump"):
            return self._extract_sources(payload.model_dump())

        sources = getattr(payload, "sources", None)
        if sources:
            return [str(source) for source in sources]
        return get_enabled_adapter_codes()

    @staticmethod
    def _extract_name(person: Any) -> str:
        if isinstance(person, str):
            return person
        if isinstance(person, dict):
            return str(person.get("name") or "")
        return str(getattr(person, "name", None) or "")

    def _execute_search(
        self,
        search: Any,
        names: list[str],
        sources: list[str],
        start_date: datetime,
        end_date: datetime,
    ) -> None:
        total_tasks = max(1, len(names) * len(sources))
        processed_tasks = 0
        total_results = 0
        failed_tasks = 0
        successful_tasks = 0

        self._repository.update_search(search.id, status="RUNNING", progress_percentage=0)

        for name in names:
            for source_code in sources:
                task_failed = False
                adapter = get_adapter(source_code)
                try:
                    raw_results = adapter.search_remote(
                        name,
                        start_date.strftime("%d/%m/%Y"),
                        end_date.strftime("%d/%m/%Y"),
                    )

                    for raw_result in raw_results:
                        try:
                            saved_count = self._process_candidate(
                                search_id=search.id,
                                person_name=name,
                                source_code=source_code,
                                adapter=adapter,
                                raw_result=raw_result,
                            )
                            total_results += saved_count
                        except (SourceStructureChangedError, ValueError, OSError):
                            task_failed = True
                        except Exception:
                            task_failed = True
                except Exception:
                    task_failed = True

                if task_failed:
                    failed_tasks += 1
                else:
                    successful_tasks += 1

                processed_tasks += 1
                progress = int((processed_tasks / total_tasks) * 100)
                self._repository.update_search(
                    search.id,
                    status="RUNNING",
                    total_results=total_results,
                    progress_percentage=progress,
                )

        if failed_tasks == 0:
            final_status = "COMPLETED"
        elif successful_tasks == 0:
            final_status = "FAILED"
        else:
            final_status = "PARTIAL"

        self._repository.update_search(
            search.id,
            status=final_status,
            total_results=total_results,
            progress_percentage=100,
        )

    def _process_candidate(
        self,
        *,
        search_id: str,
        person_name: str,
        source_code: str,
        adapter: Any,
        raw_result: dict[str, object],
    ) -> int:
        metadata = adapter.normalize_metadata(raw_result)
        edition_id = metadata.get("edition_id")
        if not edition_id:
            raise SourceStructureChangedError("Resultado sem identificador de edição")

        self._repository.ensure_source(adapter.get_source_info())
        self._repository.ensure_edition(source_code, metadata)

        pdf_bytes = adapter.download_edition(str(edition_id))
        pages = self._pdf_parser.extract_pages(pdf_bytes)
        if not any(str(page.get("text") or "").strip() for page in pages):
            raise ValueError("OCR_REQUIRED")

        file_hash = hashlib.sha256(pdf_bytes).hexdigest()
        saved_count = 0
        normalized_person = normalize_name(person_name)

        for page in pages:
            page_text = str(page.get("text") or "")
            excerpt = self._find_excerpt(page_text, normalized_person)
            if not excerpt:
                continue

            match_type, similarity = self._name_matching.match(person_name, person_name)
            if match_type == "NO_MATCH":
                continue

            category, act_effect = self._classification.classify_with_effect(excerpt)
            publication_date = metadata.get("publication_date")
            result = self._repository.save_result(
                search_id=search_id,
                person_name=person_name,
                source_code=source_code,
                original_name=person_name,
                found_name=person_name,
                normalized_found_name=normalized_person,
                match_type="NORMALIZED" if match_type == "EXACT" else match_type,
                similarity=similarity,
                category=category,
                act_effect=act_effect,
                publication_date=publication_date,
                page=str(page.get("page") or ""),
                excerpt=excerpt,
                original_url=str(metadata.get("original_url") or ""),
                edition_id=str(edition_id),
                publication_id=None,
            )
            self._repository.save_evidence(
                result_id=result.id,
                edition=str(metadata.get("edition_number") or ""),
                source=source_code,
                page=str(page.get("page") or ""),
                excerpt=excerpt,
                original_url=str(metadata.get("file_url") or metadata.get("original_url") or ""),
                file_hash=file_hash,
            )
            saved_count += 1

        return saved_count

    @staticmethod
    def _find_excerpt(page_text: str, normalized_person: str) -> str | None:
        lines = [" ".join(line.split()) for line in page_text.splitlines() if line.strip()]
        if not lines:
            return None

        for index in range(len(lines)):
            start = max(0, index - 2)
            end = min(len(lines), index + 4)
            block = "\n".join(lines[start:end])
            if normalized_person in normalize_name(block):
                return block[:2500]
        return None

    @staticmethod
    def _parse_date(value: Any) -> datetime:
        if isinstance(value, datetime):
            return value
        if isinstance(value, date):
            return datetime(value.year, value.month, value.day)
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        raise ValueError("Invalid date value")
