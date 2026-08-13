from datetime import date, datetime
import hashlib
from typing import Any

import requests

from app.adapters.registry import (
    category_allowed_for_scope,
    get_adapter,
    get_enabled_adapter_codes,
    get_physical_source_id,
    get_scope_info,
)
from app.core.exceptions import SourceStructureChangedError
from app.database.repositories.search_repository import SearchRepository
from app.parsers.pdf_parser import PDFParser
from app.services.candidate_discovery import discover_candidates
from app.services.classification_service import ClassificationService
from app.services.found_name_extractor import extract_found_name
from app.services.name_matching_service import NameMatchingService
from app.utils.names import normalize_name


class SearchService:
    def __init__(self, repository: Any | None = None) -> None:
        self._repository = repository or SearchRepository()
        self._name_matching = NameMatchingService()
        self._classification = ClassificationService()
        self._pdf_parser = PDFParser()

    def create_search(self, payload: Any, run_processing: bool = False) -> Any:
        names = self._prepare_names(self._extract_names(payload))
        if not names:
            raise ValueError("Informe pelo menos um nome de pessoa; cabeçalhos como NOME são ignorados")

        sources = self._extract_sources(payload)
        allowed_sources = get_enabled_adapter_codes()
        invalid_sources = [source for source in sources if source not in allowed_sources]
        if invalid_sources:
            raise ValueError(f"Invalid sources: {', '.join(invalid_sources)}")

        start_date = self._parse_date(getattr(payload, "start_date", None))
        end_date = self._parse_date(getattr(payload, "end_date", None))
        if start_date > end_date:
            raise ValueError("start_date must not be after end_date")

        ensured_physical_sources: set[str] = set()
        for source_code in sources:
            # SearchSource aponta para o escopo lógico (PREF/PREV).
            self._repository.ensure_source(get_scope_info(source_code))

            # Edition aponta para a fonte física do Diário.
            physical_source_id = get_physical_source_id(source_code)
            if physical_source_id not in ensured_physical_sources:
                adapter = get_adapter(source_code)
                self._repository.ensure_source(adapter.get_source_info())
                ensured_physical_sources.add(physical_source_id)

        search = self._repository.create_search(
            names=names,
            start_date=start_date,
            end_date=end_date,
            source_codes=sources,
        )

        if run_processing:
            self._execute_search(search, names, sources, start_date, end_date)

        return self._repository.get_search(search.id)

    def run_search(self, search_id: str) -> Any:
        search = self.get_search(search_id)
        if search is None:
            raise ValueError(f"Search {search_id} not found")

        names = [str(item.name) for item in self.list_search_people(search_id)]
        sources = [
            str(item.source_id)
            for item in self.get_search_sources(search_id)
            if bool(item.selected)
        ]
        try:
            self._execute_search(
                search,
                names,
                sources,
                self._parse_date(search.start_date),
                self._parse_date(search.end_date),
            )
        except Exception as exc:
            if self._cancel_requested(search_id):
                self._mark_cancelled(search_id)
            else:
                for item in self.get_search_sources(search_id):
                    if str(item.status) in {"PENDING", "RUNNING"}:
                        self._repository.update_search_source(
                            search_id,
                            str(item.source_id),
                            status="FAILED",
                            error_type=self._classify_error(exc),
                            error_message=str(exc),
                        )
                self._repository.update_search(search_id, status="FAILED")
        return self.get_search(search_id)

    def request_cancel(self, search_id: str) -> Any:
        return self._repository.request_search_cancel(search_id)

    def delete_search(self, search_id: str) -> bool:
        return bool(self._repository.delete_search(search_id))

    def list_searches(self) -> list[Any]:
        return self._repository.list_searches()

    def get_search(self, search_id: str) -> Any:
        return self._repository.get_search(search_id)

    def get_search_sources(self, search_id: str) -> list[Any]:
        return self._repository.get_search_sources(search_id)

    def list_search_people(self, search_id: str) -> list[Any]:
        return self._repository.list_search_people(search_id)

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

    def build_report_rows(self, search_id: str) -> list[dict[str, Any]]:
        search = self.get_search(search_id)
        if search is None:
            raise ValueError(f"Search {search_id} not found")

        people = self.list_search_people(search_id)
        results = self.list_results(search_id)
        sources = self.get_search_sources(search_id)
        results_by_person: dict[str, list[Any]] = {}
        for result in results:
            results_by_person.setdefault(str(result.person_id), []).append(result)

        incomplete = any(str(item.status) != "COMPLETED" for item in sources)
        rows: list[dict[str, Any]] = []
        for person in people:
            person_results = results_by_person.get(str(person.id), [])
            if not person_results:
                rows.append(
                    {
                        "nome": person.name,
                        "status": "PESQUISA_INCOMPLETA" if incomplete else "SEM_EVENTO_RELEVANTE",
                        "categoria": "",
                        "efeito": "",
                        "data_publicacao": "",
                        "fonte": "",
                        "pagina": "",
                        "trecho": "",
                        "link": "",
                        "publication_id": "",
                    }
                )
                continue

            for result in person_results:
                rows.append(
                    {
                        "nome": person.name,
                        "status": self._human_status(str(result.category), str(result.act_effect)),
                        "categoria": result.category,
                        "efeito": result.act_effect,
                        "data_publicacao": result.publication_date.date().isoformat() if result.publication_date else "",
                        "fonte": result.source_id,
                        "pagina": result.page or "",
                        "trecho": result.excerpt or "",
                        "link": result.original_url or "",
                        "publication_id": result.publication_id or "",
                    }
                )
        return rows

    @staticmethod
    def _human_status(category: str, act_effect: str) -> str:
        labels = {
            "EXONERATION": "EXONERADO(A)",
            "DISMISSAL": "DEMITIDO(A)",
            "SEPARATION": "DESLIGADO(A)",
            "VACANCY": "VACANCIA",
            "RETIREMENT": "APOSENTADORIA",
            "PENSION": "PENSAO/PENSIONISTA",
            "RELEVANT_LEAVE": "LICENCA/AFASTAMENTO_RELEVANTE",
            "MUNICIPAL_TO_STATE": "MOVIMENTACAO_MUNICIPIO_ESTADO",
            "POSSIBLE_INTERGOVERNMENTAL_MOVEMENT": "POSSIVEL_MOVIMENTACAO_MUNICIPIO_ESTADO",
        }
        status = labels.get(category, category or "EVENTO_RELEVANTE")
        if act_effect == "REQUESTED":
            return f"{status} - A PEDIDO"
        return status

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

    @staticmethod
    def _prepare_names(raw_names: list[str]) -> list[str]:
        ignored_headers = {
            "NOME",
            "NOMES",
            "NOME COMPLETO",
            "NOME DO SERVIDOR",
            "NOME DA SERVIDORA",
            "SERVIDOR",
            "SERVIDORA",
            "SERVIDORES",
            "FUNCIONARIO",
            "FUNCIONARIA",
        }
        prepared: list[str] = []
        seen: set[str] = set()
        for raw_name in raw_names:
            name = " ".join(str(raw_name).strip().split())
            normalized = normalize_name(name)
            if not name or normalized in ignored_headers or normalized in seen:
                continue
            seen.add(normalized)
            prepared.append(name)
        return prepared

    def _execute_search(self, search: Any, names: list[str], sources: list[str], start_date: datetime, end_date: datetime) -> None:
        total_tasks = max(1, len(names) * len(sources))
        processed_tasks = 0
        total_results = 0
        edition_keys: set[str] = set()
        source_statuses: list[str] = []

        # Cache válido apenas durante esta pesquisa. A chave física impede que PREF e
        # PREV consultem/baixem/processem o mesmo Diário duas vezes.
        discovery_cache: dict[tuple[str, str, str, str], list[dict[str, object]]] = {}
        edition_cache: dict[str, tuple[list[dict[str, object]], str]] = {}

        if self._cancel_requested(search.id):
            self._mark_cancelled(search.id)
            return

        self._repository.update_search(search.id, status="RUNNING", progress_percentage=0)

        for source_code in sources:
            if self._cancel_requested(search.id):
                self._mark_cancelled(search.id)
                return

            adapter = get_adapter(source_code)
            physical_source_id = get_physical_source_id(source_code)
            self._repository.update_search_source(search.id, source_code, status="RUNNING")

            source_successes = 0
            source_failures = 0
            last_error_type: str | None = None
            last_error_message: str | None = None

            for name in names:
                if self._cancel_requested(search.id):
                    self._mark_cancelled(search.id)
                    return

                task_had_failure = False
                task_had_success = False
                discovery_key = (
                    physical_source_id,
                    normalize_name(name),
                    start_date.date().isoformat(),
                    end_date.date().isoformat(),
                )
                try:
                    if discovery_key not in discovery_cache:
                        discovery_cache[discovery_key] = discover_candidates(adapter, name, start_date, end_date)
                    raw_results = discovery_cache[discovery_key]
                    task_had_success = True

                    candidate_count = max(1, len(raw_results))
                    for candidate_index, raw_result in enumerate(raw_results, start=1):
                        if self._cancel_requested(search.id):
                            self._mark_cancelled(search.id)
                            return

                        external_id = str(raw_result.get("edition_id") or "")
                        if external_id:
                            edition_keys.add(f"{physical_source_id}:{external_id}")
                        try:
                            total_results += self._process_candidate(
                                search_id=search.id,
                                person_name=name,
                                source_code=source_code,
                                adapter=adapter,
                                raw_result=raw_result,
                                edition_cache=edition_cache,
                            )
                        except Exception as exc:
                            task_had_failure = True
                            last_error_type = self._classify_error(exc)
                            last_error_message = str(exc)

                        partial_progress = int(
                            ((processed_tasks + (candidate_index / candidate_count)) / total_tasks) * 100
                        )
                        self._repository.update_search(
                            search.id,
                            status="RUNNING",
                            total_editions=len(edition_keys),
                            total_results=total_results,
                            progress_percentage=min(99, partial_progress),
                        )
                except Exception as exc:
                    task_had_failure = True
                    last_error_type = self._classify_error(exc)
                    last_error_message = str(exc)

                if task_had_success:
                    source_successes += 1
                if task_had_failure:
                    source_failures += 1

                processed_tasks += 1
                self._repository.update_search(
                    search.id,
                    status="RUNNING",
                    total_editions=len(edition_keys),
                    total_results=total_results,
                    progress_percentage=min(99, int((processed_tasks / total_tasks) * 100)),
                )

            if source_failures == 0:
                source_status = "COMPLETED"
                last_error_type = None
                last_error_message = None
            elif source_successes == 0:
                source_status = "FAILED"
            else:
                source_status = "PARTIAL"

            self._repository.update_search_source(
                search.id,
                source_code,
                status=source_status,
                error_type=last_error_type,
                error_message=last_error_message,
            )
            source_statuses.append(source_status)

        if self._cancel_requested(search.id):
            self._mark_cancelled(search.id)
            return

        if source_statuses and all(status == "COMPLETED" for status in source_statuses):
            final_status = "COMPLETED"
        elif source_statuses and all(status == "FAILED" for status in source_statuses):
            final_status = "FAILED"
        else:
            final_status = "PARTIAL"

        self._repository.update_search(
            search.id,
            status=final_status,
            total_editions=len(edition_keys),
            total_results=total_results,
            progress_percentage=100,
        )

    def _cancel_requested(self, search_id: str) -> bool:
        checker = getattr(self._repository, "is_cancel_requested", None)
        return bool(checker(search_id)) if callable(checker) else False

    def _mark_cancelled(self, search_id: str) -> None:
        for item in self.get_search_sources(search_id):
            if str(item.status) in {"PENDING", "RUNNING"}:
                self._repository.update_search_source(
                    search_id,
                    str(item.source_id),
                    status="CANCELLED",
                    error_type=None,
                    error_message=None,
                )
        self._repository.update_search(search_id, status="CANCELLED")

    def _process_candidate(
        self,
        *,
        search_id: str,
        person_name: str,
        source_code: str,
        adapter: Any,
        raw_result: dict[str, object],
        edition_cache: dict[str, tuple[list[dict[str, object]], str]],
    ) -> int:
        metadata = adapter.normalize_metadata(raw_result)
        external_edition_id = metadata.get("edition_id")
        if not external_edition_id:
            raise SourceStructureChangedError("Resultado sem identificador de edição")

        physical_source_id = get_physical_source_id(source_code)
        self._repository.ensure_source(adapter.get_source_info())
        edition = self._repository.ensure_edition(physical_source_id, metadata)

        cache_key = edition.id
        if cache_key not in edition_cache:
            pdf_bytes = adapter.download_edition(str(external_edition_id))
            pages = self._pdf_parser.extract_pages(pdf_bytes)
            if not any(str(page.get("text") or "").strip() for page in pages):
                raise ValueError("OCR_REQUIRED")
            edition_cache[cache_key] = (pages, hashlib.sha256(pdf_bytes).hexdigest())

        pages, file_hash = edition_cache[cache_key]
        saved_count = 0
        normalized_person = normalize_name(person_name)

        for page in pages:
            page_text = str(page.get("text") or "")
            excerpt = self._find_excerpt(page_text, normalized_person)
            if not excerpt:
                continue

            category, act_effect = self._classification.classify_with_effect(excerpt)
            if not self._classification.is_relevant(category):
                continue
            if not category_allowed_for_scope(source_code, category):
                continue

            page_number = str(page.get("page") or "")
            source_url = str(metadata.get("file_url") or metadata.get("original_url") or "")
            publication = self._repository.ensure_publication(
                edition_id=edition.id,
                page=page_number,
                excerpt=excerpt,
                original_url=source_url,
                category=category,
            )
            found_name = extract_found_name(excerpt, person_name)
            normalized_found_name = normalize_name(found_name)
            match_type, similarity = self._name_matching.match(person_name, found_name)
            if match_type == "NO_MATCH":
                found_name = person_name
                normalized_found_name = normalized_person
                match_type = "NORMALIZED"
                similarity = 1.0

            result = self._repository.save_result(
                search_id=search_id,
                person_name=person_name,
                source_code=source_code,
                original_name=person_name,
                found_name=found_name,
                normalized_found_name=normalized_found_name,
                match_type=match_type,
                similarity=similarity,
                category=category,
                act_effect=act_effect,
                publication_date=metadata.get("publication_date"),
                page=page_number,
                excerpt=excerpt,
                original_url=source_url,
                edition_id=edition.id,
                publication_id=publication.id,
            )
            self._repository.save_evidence(
                result_id=result.id,
                edition=str(metadata.get("edition_number") or ""),
                source=source_code,
                page=page_number,
                excerpt=excerpt,
                original_url=source_url,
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
            start = max(0, index - 5)
            end = min(len(lines), index + 7)
            block = "\n".join(lines[start:end])
            if normalized_person in normalize_name(block):
                return block[:2500]
        return None

    @staticmethod
    def _classify_error(exc: Exception) -> str:
        if isinstance(exc, SourceStructureChangedError):
            return "SOURCE_STRUCTURE_CHANGED"
        if isinstance(exc, requests.Timeout):
            return "TIMEOUT"
        if isinstance(exc, requests.ConnectionError):
            return "SOURCE_UNAVAILABLE"
        if isinstance(exc, requests.RequestException):
            return "SOURCE_REQUEST_ERROR"
        if str(exc) == "OCR_REQUIRED":
            return "OCR_REQUIRED"
        return "PROCESSING_ERROR"

    @staticmethod
    def _parse_date(value: Any) -> datetime:
        if isinstance(value, datetime):
            return value
        if isinstance(value, date):
            return datetime(value.year, value.month, value.day)
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        raise ValueError("Invalid date value")
