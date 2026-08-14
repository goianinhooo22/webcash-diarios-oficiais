from concurrent.futures import as_completed, ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date, datetime
import hashlib
import re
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
from app.core.config import settings
from app.database.repositories.search_repository import SearchRepository
from app.database.session import database_write_lock
from app.parsers.pdf_parser import extract_pages_and_hash, PDFParser
from app.services.candidate_discovery import discover_candidates, list_editions_complete
from app.services.classification_service import ClassificationService
from app.services.edition_content_cache import EditionContentCache
from app.services.edition_text_index import EditionTextIndex, get_shared_edition_text_index
from app.services.found_name_extractor import extract_found_name
from app.services.name_matching_service import NameMatchingService
from app.utils.names import normalize_name
from app.utils.text_normalization import normalize_text


class _SearchCancelled(Exception):
    pass


_FULL_OFFICIAL_VERIFICATION_SOURCES = frozenset({"TOCANTINS_IGEPREV"})
_LOCAL_INDEXED_OFFICIAL_SOURCES = frozenset(
    {"TOCANTINS_SECAD", "TOCANTINS_IGEPREV"}
)


class SearchService:
    def __init__(
        self,
        repository: Any | None = None,
        cancel_event: Any | None = None,
        edition_cache: EditionContentCache | None = None,
        text_index: EditionTextIndex | None = None,
    ) -> None:
        owns_repository = repository is None
        self._owns_repository = owns_repository
        self._repository = repository or SearchRepository()
        self._cancel_event = cancel_event
        self._name_matching = NameMatchingService()
        self._classification = ClassificationService()
        self._pdf_parser = PDFParser()
        self._edition_content_cache = edition_cache or EditionContentCache(
            enabled=owns_repository and settings.edition_cache_enabled
        )
        self._edition_text_index = (
            text_index
            if text_index is not None
            else (
                get_shared_edition_text_index()
                if owns_repository
                else EditionTextIndex(enabled=False)
            )
        )

    def close(self) -> None:
        closer = getattr(self._repository, "close", None)
        if callable(closer):
            closer()

    def _commit_pending(self) -> None:
        committer = getattr(self._repository, "commit_pending", None)
        if callable(committer):
            committer()

    def _rollback_pending(self) -> None:
        rollback = getattr(self._repository, "rollback_pending", None)
        if callable(rollback):
            rollback()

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

        with database_write_lock:
            try:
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
            except Exception:
                self._rollback_pending()
                raise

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
                self.fail_search(search_id, exc)
        return self.get_search(search_id)

    def fail_search(self, search_id: str, exc: Exception) -> Any:
        search = self.get_search(search_id)
        if search is None:
            raise ValueError(f"Search {search_id} not found")
        if str(search.status) in {"COMPLETED", "PARTIAL", "FAILED", "CANCELLED"}:
            return search
        if self._cancel_requested(search_id):
            self._mark_cancelled(search_id)
            return self.get_search(search_id)

        error_type = self._classify_error(exc)
        task_getter = getattr(self._repository, "get_search_tasks", None)
        task_updater = getattr(self._repository, "update_search_task", None)
        if callable(task_getter) and callable(task_updater):
            for task in task_getter(search_id):
                if str(task.status) == "RUNNING":
                    task_updater(
                        search_id,
                        str(task.person_id),
                        str(task.source_id),
                        status="FAILED",
                        error_type=error_type,
                        error_message=str(exc),
                    )
        for item in self.get_search_sources(search_id):
            if str(item.status) in {"PENDING", "RUNNING"}:
                self._repository.update_search_source(
                    search_id,
                    str(item.source_id),
                    status="FAILED",
                    error_type=error_type,
                    error_message=str(exc),
                )
        return self._repository.update_search(search_id, status="FAILED")

    def ensure_terminal(self, search_id: str) -> Any:
        search = self.get_search(search_id)
        if search is None:
            return None
        if str(search.status) not in {"PENDING", "RUNNING", "CANCEL_REQUESTED"}:
            return search
        if self._cancel_requested(search_id):
            self._mark_cancelled(search_id)
            return self.get_search(search_id)
        return self.fail_search(
            search_id,
            RuntimeError("A execução da pesquisa terminou antes de concluir todas as etapas"),
        )

    def request_cancel(self, search_id: str) -> Any:
        return self._repository.request_search_cancel(search_id)

    def finalize_cancel(self, search_id: str) -> Any:
        self._mark_cancelled(search_id)
        return self.get_search(search_id)

    def prepare_resume(self, search_id: str) -> Any:
        return self._repository.prepare_search_resume(search_id)

    def delete_search(self, search_id: str) -> bool:
        return bool(self._repository.delete_search(search_id))

    def delete_searches(self, search_ids: list[str] | None = None) -> list[str]:
        return list(self._repository.delete_searches(search_ids))

    def list_searches(self) -> list[Any]:
        return self._repository.list_searches()

    def get_search(self, search_id: str) -> Any:
        return self._repository.get_search(search_id)

    def get_search_sources(self, search_id: str) -> list[Any]:
        return self._repository.get_search_sources(search_id)

    def get_search_tasks(self, search_id: str) -> list[Any]:
        getter = getattr(self._repository, "get_search_tasks", None)
        return list(getter(search_id)) if callable(getter) else []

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
        task_getter = getattr(self._repository, "get_search_tasks", None)
        task_updater = getattr(self._repository, "update_search_task", None)
        tracked_tasks = list(task_getter(search.id)) if callable(task_getter) else []
        task_tracking = bool(tracked_tasks) and callable(task_updater)

        people_by_id = {
            str(person.id): str(person.name)
            for person in self.list_search_people(search.id)
        } if task_tracking else {}
        tasks_by_source: dict[str, list[Any]] = {}
        for task in tracked_tasks:
            tasks_by_source.setdefault(str(task.source_id), []).append(task)

        total_tasks = max(1, len(tracked_tasks) if task_tracking else len(names) * len(sources))
        processed_tasks = (
            sum(1 for task in tracked_tasks if str(task.status) == "COMPLETED")
            if task_tracking
            else 0
        )
        result_lister = getattr(self._repository, "list_results", None)
        existing_results = list(result_lister(search.id)) if callable(result_lister) else []
        total_results = len(existing_results)
        edition_keys = {
            str(result.edition_id)
            for result in existing_results
            if getattr(result, "edition_id", None)
        }
        initial_total_editions = int(getattr(search, "total_editions", 0) or 0)
        source_statuses: list[str] = []

        # Cache válido apenas durante esta execução. A chave física impede que PREF e
        # PREV consultem/baixem/processem o mesmo Diário duas vezes.
        discovery_cache: dict[
            tuple[str, str, str, str],
            list[dict[str, object]] | Exception,
        ] = {}
        edition_cache: dict[str, tuple[list[dict[str, object]], str]] = {}

        if self._cancel_requested(search.id):
            self._mark_cancelled(search.id)
            return

        starting_progress = max(
            int(getattr(search, "progress_percentage", 0) or 0),
            self._overall_progress(
                processed_tasks,
                total_tasks,
                discovery_complete=False,
            ),
        )
        self._repository.update_search(
            search.id,
            status="RUNNING",
            progress_percentage=starting_progress,
        )
        progress_floor = starting_progress

        for source_code in sources:
            if self._cancel_requested(search.id):
                self._mark_cancelled(search.id)
                return

            source_tasks = tasks_by_source.get(source_code, [])
            if task_tracking and source_tasks and all(
                str(task.status) == "COMPLETED" for task in source_tasks
            ):
                source_statuses.append("COMPLETED")
                continue

            adapter = get_adapter(source_code)
            physical_source_id = get_physical_source_id(source_code)
            source_update: dict[str, object] = {"status": "RUNNING"}
            if source_code in _LOCAL_INDEXED_OFFICIAL_SOURCES:
                source_update.update(
                    verification_status="PRIMARY_RUNNING",
                    verification_processed=0,
                    verification_total=0,
                    verification_message=(
                        "Preparando a pesquisa local com conferência no Diário Oficial."
                    ),
                )
            self._repository.update_search_source(
                search.id,
                source_code,
                **source_update,
            )

            source_successes = 0
            source_failures = 0
            last_error_type: str | None = None
            last_error_message: str | None = None
            work_items: list[tuple[Any | None, str]] = (
                [
                    (task, people_by_id.get(str(task.person_id), ""))
                    for task in source_tasks
                    if str(task.status) != "COMPLETED"
                ]
                if task_tracking and source_tasks
                else [(None, name) for name in names]
            )

            # Fontes com conferência oficial completa usam o índice textual local
            # como caminho principal. Isso elimina centenas de consultas remotas
            # por nome e pesquisa todos os nomes no mesmo conjunto de edições.
            if (
                task_tracking
                and source_code in _LOCAL_INDEXED_OFFICIAL_SOURCES
                and self._edition_text_index.enabled
                and work_items
            ):
                try:
                    source_progress_start = max(
                        progress_floor,
                        self._overall_progress(
                            processed_tasks,
                            total_tasks,
                            discovery_complete=True,
                        ),
                    )
                    source_progress_end = max(
                        source_progress_start,
                        self._overall_progress(
                            processed_tasks + len(work_items),
                            total_tasks,
                            discovery_complete=True,
                        ),
                    )
                    indexed_results, indexed_edition_keys = (
                        self._verify_unresolved_names_against_full_period(
                            search_id=search.id,
                            source_code=source_code,
                            adapter=adapter,
                            unresolved_items=[
                                (task, name)
                                for task, name in work_items
                                if task is not None
                            ],
                            start_date=start_date,
                            end_date=end_date,
                            edition_cache=edition_cache,
                            progress_start=source_progress_start,
                            progress_end=source_progress_end,
                        )
                    )
                    total_results += indexed_results
                    edition_keys.update(indexed_edition_keys)
                    processed_tasks += len(work_items)
                    self._repository.update_search_source(
                        search.id,
                        source_code,
                        status="COMPLETED",
                        error_type=None,
                        error_message=None,
                    )
                    self._repository.update_search(
                        search.id,
                        status="RUNNING",
                        total_editions=max(initial_total_editions, len(edition_keys)),
                        total_results=total_results,
                        progress_percentage=max(
                            progress_floor,
                            self._overall_progress(
                                processed_tasks,
                                total_tasks,
                                discovery_complete=True,
                            ),
                        ),
                    )
                    source_statuses.append("COMPLETED")
                    continue
                except _SearchCancelled:
                    self._mark_cancelled(search.id)
                    return
                except Exception as exc:
                    # A conferência tradicional continua disponível como última
                    # proteção caso o índice local fique indisponível.
                    self._repository.update_search_source(
                        search.id,
                        source_code,
                        status="RUNNING",
                        verification_status="INCOMPLETE",
                        verification_message=(
                            "Índice local indisponível; retomando a pesquisa oficial tradicional. "
                            f"Motivo: {exc}"
                        ),
                    )

            discovery_workers = max(1, settings.search_discovery_workers)
            for batch_start in range(0, len(work_items), discovery_workers):
                batch = work_items[batch_start : batch_start + discovery_workers]
                if self._cancel_requested(search.id):
                    self._mark_cancelled(search.id)
                    return

                first_task = batch[0][0] if batch else None
                if first_task is not None:
                    task_updater(
                        search.id,
                        str(first_task.person_id),
                        source_code,
                        status="RUNNING",
                        total_candidates=0,
                        processed_candidates=0,
                    )

                self._prepare_discovery_batch(
                    source_code=source_code,
                    physical_source_id=physical_source_id,
                    work_items=batch,
                    start_date=start_date,
                    end_date=end_date,
                    discovery_cache=discovery_cache,
                )

                for task, name in batch:
                    if self._cancel_requested(search.id):
                        self._mark_cancelled(search.id)
                        return

                    if not name:
                        task_had_failure = True
                        task_had_success = False
                        last_error_type = "PROCESSING_ERROR"
                        last_error_message = "Nome da etapa de pesquisa não encontrado"
                    else:
                        task_had_failure = False
                        task_had_success = False

                    if task is not None:
                        task_updater(
                            search.id,
                            str(task.person_id),
                            source_code,
                            status="RUNNING",
                            total_candidates=0,
                            processed_candidates=0,
                        )

                    discovery_key = self._discovery_key(
                        physical_source_id,
                        name,
                        start_date,
                        end_date,
                    )
                    try:
                        if not name:
                            raise ValueError(last_error_message)
                        discovered = discovery_cache[discovery_key]
                        if isinstance(discovered, Exception):
                            raise discovered
                        raw_results = discovered
                        task_had_success = True

                        if task is not None:
                            task_updater(
                                search.id,
                                str(task.person_id),
                                source_code,
                                status="RUNNING",
                                total_candidates=len(raw_results),
                                processed_candidates=0,
                            )
                        self._repository.update_search(
                            search.id,
                            status="RUNNING",
                            progress_percentage=max(
                                progress_floor,
                                self._overall_progress(
                                    processed_tasks,
                                    total_tasks,
                                    discovery_complete=True,
                                ),
                            ),
                        )

                        candidate_count = max(1, len(raw_results))
                        edition_workers = max(1, settings.search_edition_workers)
                        for candidate_start in range(0, len(raw_results), edition_workers):
                            candidate_batch = raw_results[
                                candidate_start : candidate_start + edition_workers
                            ]
                            prefetch_errors = self._prefetch_candidate_batch(
                                source_code=source_code,
                                physical_source_id=physical_source_id,
                                candidates=candidate_batch,
                            )

                            for batch_index, raw_result in enumerate(candidate_batch, start=1):
                                candidate_index = candidate_start + batch_index
                                if self._cancel_requested(search.id):
                                    self._mark_cancelled(search.id)
                                    return

                                external_id = str(raw_result.get("edition_id") or "")
                                if external_id:
                                    edition_keys.add(f"{physical_source_id}:{external_id}")
                                try:
                                    if external_id in prefetch_errors:
                                        raise prefetch_errors[external_id]
                                    total_results += self._process_candidate(
                                        search_id=search.id,
                                        person_name=name,
                                        source_code=source_code,
                                        adapter=adapter,
                                        raw_result=raw_result,
                                        edition_cache=edition_cache,
                                    )
                                except _SearchCancelled:
                                    self._mark_cancelled(search.id)
                                    return
                                except Exception as exc:
                                    task_had_failure = True
                                    last_error_type = self._classify_error(exc)
                                    last_error_message = str(exc)

                                if task is not None:
                                    task_updater(
                                        search.id,
                                        str(task.person_id),
                                        source_code,
                                        status="RUNNING",
                                        error_type=last_error_type if task_had_failure else None,
                                        error_message=last_error_message if task_had_failure else None,
                                        total_candidates=len(raw_results),
                                        processed_candidates=candidate_index,
                                    )

                                self._repository.update_search(
                                    search.id,
                                    status="RUNNING",
                                    total_editions=max(initial_total_editions, len(edition_keys)),
                                    total_results=total_results,
                                    progress_percentage=max(
                                        progress_floor,
                                        self._overall_progress(
                                            processed_tasks,
                                            total_tasks,
                                            discovery_complete=True,
                                            candidate_index=candidate_index,
                                            candidate_count=candidate_count,
                                        ),
                                    ),
                                )
                    except Exception as exc:
                        task_had_failure = True
                        last_error_type = self._classify_error(exc)
                        last_error_message = str(exc)

                    if task_had_success:
                        source_successes += 1
                    if task_had_failure:
                        source_failures += 1

                    if task is not None:
                        task_updater(
                            search.id,
                            str(task.person_id),
                            source_code,
                            status="FAILED" if task_had_failure else "COMPLETED",
                            error_type=last_error_type if task_had_failure else None,
                            error_message=last_error_message if task_had_failure else None,
                        )

                    processed_tasks += 1
                    self._repository.update_search(
                        search.id,
                        status="RUNNING",
                        total_editions=max(initial_total_editions, len(edition_keys)),
                        total_results=total_results,
                        progress_percentage=max(
                            progress_floor,
                            self._overall_progress(
                                processed_tasks,
                                total_tasks,
                                discovery_complete=True,
                            ),
                        ),
                    )

            if task_tracking and source_code in _FULL_OFFICIAL_VERIFICATION_SOURCES:
                refreshed_results = (
                    list(result_lister(search.id)) if callable(result_lister) else []
                )
                resolved_names = {
                    normalize_name(str(result.original_name))
                    for result in refreshed_results
                    if str(getattr(result, "source_id", "")) == source_code
                }
                unresolved_items = [
                    (task, people_by_id.get(str(task.person_id), ""))
                    for task in source_tasks
                    if normalize_name(people_by_id.get(str(task.person_id), ""))
                    not in resolved_names
                ]
                if unresolved_items:
                    try:
                        verified_results, verified_edition_keys = (
                            self._verify_unresolved_names_against_full_period(
                                search_id=search.id,
                                source_code=source_code,
                                adapter=adapter,
                                unresolved_items=unresolved_items,
                                start_date=start_date,
                                end_date=end_date,
                                edition_cache=edition_cache,
                                progress_start=95,
                                progress_end=99,
                            )
                        )
                        total_results += verified_results
                        edition_keys.update(verified_edition_keys)
                    except _SearchCancelled:
                        self._mark_cancelled(search.id)
                        return
                    except Exception as exc:
                        source_failures += 1
                        last_error_type = self._classify_error(exc)
                        last_error_message = str(exc)
                        self._repository.update_search_source(
                            search.id,
                            source_code,
                            status="RUNNING",
                            verification_status="INCOMPLETE",
                            verification_message=last_error_message,
                        )
                        sentinel_task = unresolved_items[0][0]
                        task_updater(
                            search.id,
                            str(sentinel_task.person_id),
                            source_code,
                            status="FAILED",
                            error_type="FULL_VERIFICATION_INCOMPLETE",
                            error_message=last_error_message,
                        )
                else:
                    self._repository.update_search_source(
                        search.id,
                        source_code,
                        status="RUNNING",
                        verification_status="NOT_REQUIRED",
                        verification_message=(
                            "Todos os nomes já receberam uma conclusão na pesquisa principal oficial."
                        ),
                    )

            if task_tracking and source_tasks:
                refreshed_tasks = [
                    task
                    for task in task_getter(search.id)
                    if str(task.source_id) == source_code
                ]
                completed_count = sum(
                    1 for task in refreshed_tasks if str(task.status) == "COMPLETED"
                )
                failed_count = sum(
                    1 for task in refreshed_tasks if str(task.status) == "FAILED"
                )
                if refreshed_tasks and completed_count == len(refreshed_tasks):
                    source_status = "COMPLETED"
                    last_error_type = None
                    last_error_message = None
                elif refreshed_tasks and failed_count == len(refreshed_tasks):
                    source_status = "FAILED"
                else:
                    source_status = "PARTIAL"
            elif source_failures == 0:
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
            total_editions=max(initial_total_editions, len(edition_keys)),
            total_results=total_results,
            progress_percentage=100,
        )

    def _verify_unresolved_names_against_full_period(
        self,
        *,
        search_id: str,
        source_code: str,
        adapter: Any,
        unresolved_items: list[tuple[Any, str]],
        start_date: datetime,
        end_date: datetime,
        edition_cache: dict[str, tuple[list[dict[str, object]], str]],
        progress_start: int = 5,
        progress_end: int = 99,
    ) -> tuple[int, set[str]]:
        if not self._edition_text_index.enabled:
            return self._verify_unresolved_names_against_full_period_sequential(
                search_id=search_id,
                source_code=source_code,
                adapter=adapter,
                unresolved_items=unresolved_items,
                start_date=start_date,
                end_date=end_date,
                edition_cache=edition_cache,
                progress_start=progress_start,
                progress_end=progress_end,
            )

        try:
            return self._verify_unresolved_names_with_local_index(
                search_id=search_id,
                source_code=source_code,
                adapter=adapter,
                unresolved_items=unresolved_items,
                start_date=start_date,
                end_date=end_date,
                edition_cache=edition_cache,
                progress_start=progress_start,
                progress_end=progress_end,
            )
        except _SearchCancelled:
            raise
        except Exception as exc:
            self._repository.update_search_source(
                search_id,
                source_code,
                status="RUNNING",
                verification_status="FULL_RUNNING",
                verification_message=(
                    "O índice local não pôde ser usado. A conferência oficial tradicional "
                    f"foi acionada automaticamente. Motivo: {exc}"
                ),
            )
            return self._verify_unresolved_names_against_full_period_sequential(
                search_id=search_id,
                source_code=source_code,
                adapter=adapter,
                unresolved_items=unresolved_items,
                start_date=start_date,
                end_date=end_date,
                edition_cache=edition_cache,
                progress_start=progress_start,
                progress_end=progress_end,
            )

    def _verify_unresolved_names_with_local_index(
        self,
        *,
        search_id: str,
        source_code: str,
        adapter: Any,
        unresolved_items: list[tuple[Any, str]],
        start_date: datetime,
        end_date: datetime,
        edition_cache: dict[str, tuple[list[dict[str, object]], str]],
        progress_start: int,
        progress_end: int,
    ) -> tuple[int, set[str]]:
        normalized_items = [
            (task, name, normalize_name(name))
            for task, name in unresolved_items
            if name and normalize_name(name)
        ]
        if not normalized_items:
            return 0, set()

        sentinel_task = normalized_items[0][0]
        sentinel_person_id = str(sentinel_task.person_id)
        self._repository.update_search_task(
            search_id,
            sentinel_person_id,
            source_code,
            status="RUNNING",
            total_candidates=0,
            processed_candidates=0,
        )
        self._repository.update_search_source(
            search_id,
            source_code,
            status="RUNNING",
            verification_status="FULL_RUNNING",
            verification_processed=0,
            verification_total=0,
            verification_message="Atualizando o índice local com as edições oficiais do período.",
        )
        self._repository.update_search(
            search_id,
            status="RUNNING",
            progress_percentage=self._source_progress(
                0,
                progress_start,
                progress_end,
            ),
        )

        candidates = list_editions_complete(adapter, start_date, end_date)
        if not candidates:
            raise SourceStructureChangedError(
                "A conferência previdenciária não conseguiu listar as edições oficiais do período"
            )

        physical_source_id = get_physical_source_id(source_code)
        candidates_by_id: dict[str, dict[str, object]] = {}
        for raw_result in candidates:
            metadata = adapter.normalize_metadata(raw_result)
            external_id = str(metadata.get("edition_id") or "").strip()
            if external_id and external_id not in candidates_by_id:
                candidates_by_id[external_id] = raw_result

        if not candidates_by_id:
            raise SourceStructureChangedError(
                "As edições oficiais do período não possuem identificadores válidos"
            )

        total_candidates = len(candidates_by_id)
        edition_keys = {
            f"{physical_source_id}:{external_id}" for external_id in candidates_by_id
        }
        missing_ids = self._edition_text_index.missing_edition_ids(
            physical_source_id,
            candidates_by_id,
        )
        already_indexed = total_candidates - len(missing_ids)

        self._repository.update_search_task(
            search_id,
            sentinel_person_id,
            source_code,
            status="RUNNING",
            total_candidates=total_candidates,
            processed_candidates=already_indexed,
        )
        self._repository.update_search_source(
            search_id,
            source_code,
            status="RUNNING",
            verification_status="FULL_RUNNING",
            verification_processed=already_indexed,
            verification_total=total_candidates,
            verification_message=(
                f"Índice local pronto em {already_indexed} de {total_candidates} edições; "
                f"{len(missing_ids)} edição(ões) precisam ser atualizadas."
            ),
        )
        self._repository.update_search(
            search_id,
            status="RUNNING",
            total_editions=total_candidates,
            progress_percentage=self._source_progress(
                int((already_indexed / max(1, total_candidates)) * 85),
                progress_start,
                progress_end,
            ),
        )

        failures: list[str] = []
        missing_candidates = [
            candidates_by_id[external_id]
            for external_id in candidates_by_id
            if external_id in missing_ids
        ]
        edition_workers = max(1, settings.search_edition_workers)
        indexed_now = 0

        for batch_start in range(0, len(missing_candidates), edition_workers):
            if self._cancel_requested(search_id):
                raise _SearchCancelled

            candidate_batch = missing_candidates[
                batch_start : batch_start + edition_workers
            ]
            prefetch_errors = self._prefetch_candidate_batch(
                source_code=source_code,
                physical_source_id=physical_source_id,
                candidates=candidate_batch,
            )

            for raw_result in candidate_batch:
                if self._cancel_requested(search_id):
                    raise _SearchCancelled

                metadata = adapter.normalize_metadata(raw_result)
                external_id = str(metadata.get("edition_id") or "").strip()
                try:
                    if external_id in prefetch_errors:
                        raise prefetch_errors[external_id]

                    cached = self._edition_content_cache.get(
                        physical_source_id,
                        external_id,
                    )
                    if cached is None:
                        def download_and_extract() -> tuple[list[dict[str, Any]], str]:
                            pdf_bytes = adapter.download_edition(external_id)
                            if self._cancel_requested(search_id):
                                raise _SearchCancelled
                            pages = self._pdf_parser.extract_pages(pdf_bytes)
                            return pages, hashlib.sha256(pdf_bytes).hexdigest()

                        pages, file_hash, _cache_hit = (
                            self._edition_content_cache.get_or_create(
                                physical_source_id,
                                external_id,
                                download_and_extract,
                            )
                        )
                    else:
                        pages, file_hash = cached

                    self._edition_text_index.index_edition(
                        source_id=physical_source_id,
                        metadata=metadata,
                        pages=pages,
                        file_hash=file_hash,
                    )
                    indexed_now += 1
                except _SearchCancelled:
                    raise
                except Exception as exc:
                    failures.append(f"edição {external_id}: {exc}")

                processed = already_indexed + indexed_now + len(failures)
                self._repository.update_search_task(
                    search_id,
                    sentinel_person_id,
                    source_code,
                    status="RUNNING",
                    total_candidates=total_candidates,
                    processed_candidates=min(total_candidates, processed),
                )
                self._repository.update_search(
                    search_id,
                    status="RUNNING",
                    total_editions=total_candidates,
                    progress_percentage=self._source_progress(
                        min(85, int((processed / max(1, total_candidates)) * 85)),
                        progress_start,
                        progress_end,
                    ),
                )
                if processed == total_candidates or processed % 5 == 0:
                    self._repository.update_search_source(
                        search_id,
                        source_code,
                        status="RUNNING",
                        verification_status="FULL_RUNNING",
                        verification_processed=min(total_candidates, processed),
                        verification_total=total_candidates,
                        verification_message=(
                            f"Base local atualizada em {min(total_candidates, processed)} "
                            f"de {total_candidates} edições oficiais."
                        ),
                    )

        if failures:
            raise RuntimeError(
                f"A atualização local falhou em {len(failures)} de {total_candidates} "
                f"edições. Primeiro erro: {failures[0]}"
            )

        if indexed_now:
            self._edition_text_index.optimize()

        self._repository.update_search_source(
            search_id,
            source_code,
            status="RUNNING",
            verification_status="FULL_RUNNING",
            verification_processed=total_candidates,
            verification_total=total_candidates,
            verification_message=(
                f"Base local atualizada. Pesquisando {len(normalized_items)} nome(s) "
                f"em {total_candidates} edições oficiais."
            ),
        )
        self._repository.update_search(
            search_id,
            status="RUNNING",
            total_editions=total_candidates,
            progress_percentage=self._source_progress(
                90,
                progress_start,
                progress_end,
            ),
        )

        matches_by_name = self._edition_text_index.find_page_matches(
            source_id=physical_source_id,
            names=[name for _task, name, _normalized in normalized_items],
            start_date=start_date,
            end_date=end_date,
        )
        names_by_normalized = {
            normalized: name for _task, name, normalized in normalized_items
        }
        names_by_edition: dict[str, list[tuple[str, set[int]]]] = {}
        for normalized_name, edition_pages in matches_by_name.items():
            name = names_by_normalized.get(normalized_name)
            if not name:
                continue
            for external_id, page_numbers in edition_pages.items():
                names_by_edition.setdefault(external_id, []).append(
                    (name, page_numbers)
                )

        saved_count = 0
        matching_editions = sorted(names_by_edition)
        for match_index, external_id in enumerate(matching_editions, start=1):
            if self._cancel_requested(search_id):
                raise _SearchCancelled
            raw_result = candidates_by_id.get(external_id)
            if raw_result is None:
                continue
            for name, page_numbers in names_by_edition[external_id]:
                saved_count += self._process_candidate(
                    search_id=search_id,
                    person_name=name,
                    source_code=source_code,
                    adapter=adapter,
                    raw_result=raw_result,
                    edition_cache=edition_cache,
                    matching_pages=page_numbers,
                )
            self._repository.update_search(
                search_id,
                status="RUNNING",
                total_editions=total_candidates,
                progress_percentage=self._source_progress(
                    min(
                        99,
                        90 + int((match_index / max(1, len(matching_editions))) * 9),
                    ),
                    progress_start,
                    progress_end,
                ),
            )

        for task, _name, _normalized_name in normalized_items:
            self._repository.update_search_task(
                search_id,
                str(task.person_id),
                source_code,
                status="COMPLETED",
                error_type=None,
                error_message=None,
                total_candidates=total_candidates,
                processed_candidates=total_candidates,
            )

        self._repository.update_search_source(
            search_id,
            source_code,
            status="RUNNING",
            verification_status="COMPLETED",
            verification_processed=total_candidates,
            verification_total=total_candidates,
            verification_message=(
                f"Pesquisa local concluída nas {total_candidates} edições oficiais do período."
            ),
        )
        return saved_count, edition_keys

    def _verify_unresolved_names_against_full_period_sequential(
        self,
        *,
        search_id: str,
        source_code: str,
        adapter: Any,
        unresolved_items: list[tuple[Any, str]],
        start_date: datetime,
        end_date: datetime,
        edition_cache: dict[str, tuple[list[dict[str, object]], str]],
        progress_start: int,
        progress_end: int,
    ) -> tuple[int, set[str]]:
        """Confere nomes sem conclusão contra todas as edições oficiais do período."""
        normalized_items = [
            (task, name, normalize_name(name))
            for task, name in unresolved_items
            if name and normalize_name(name)
        ]
        if not normalized_items:
            return 0, set()

        sentinel_task = normalized_items[0][0]
        sentinel_person_id = str(sentinel_task.person_id)
        self._repository.update_search_task(
            search_id,
            sentinel_person_id,
            source_code,
            status="RUNNING",
            total_candidates=0,
            processed_candidates=0,
        )
        self._repository.update_search_source(
            search_id,
            source_code,
            status="RUNNING",
            verification_status="FULL_RUNNING",
            verification_processed=0,
            verification_total=0,
            verification_message=(
                "Conferindo os nomes sem conclusão em todas as edições oficiais do período."
            ),
        )
        self._repository.update_search(
            search_id,
            status="RUNNING",
            progress_percentage=self._source_progress(
                0,
                progress_start,
                progress_end,
            ),
        )

        candidates = list_editions_complete(adapter, start_date, end_date)
        if not candidates:
            raise SourceStructureChangedError(
                "A conferência previdenciária não conseguiu listar as edições oficiais do período"
            )

        total_candidates = len(candidates)
        physical_source_id = get_physical_source_id(source_code)
        self._repository.update_search_task(
            search_id,
            sentinel_person_id,
            source_code,
            status="RUNNING",
            total_candidates=total_candidates,
            processed_candidates=0,
        )
        self._repository.update_search_source(
            search_id,
            source_code,
            status="RUNNING",
            verification_status="FULL_RUNNING",
            verification_processed=0,
            verification_total=total_candidates,
            verification_message=(
                f"Conferência oficial completa preparada para {total_candidates} edições."
            ),
        )
        self._repository.update_search(
            search_id,
            status="RUNNING",
            total_editions=total_candidates,
            progress_percentage=self._source_progress(
                0,
                progress_start,
                progress_end,
            ),
        )

        saved_count = 0
        edition_keys: set[str] = set()
        failures: list[str] = []

        for candidate_index, raw_result in enumerate(candidates, start=1):
            if self._cancel_requested(search_id):
                raise _SearchCancelled

            metadata = adapter.normalize_metadata(raw_result)
            external_id = str(metadata.get("edition_id") or "").strip()
            if not external_id:
                failures.append("edição sem identificador")
                continue
            edition_keys.add(f"{physical_source_id}:{external_id}")

            try:
                def download_and_extract() -> tuple[list[dict[str, Any]], str]:
                    pdf_bytes = adapter.download_edition(external_id)
                    if self._cancel_requested(search_id):
                        raise _SearchCancelled
                    pages = self._pdf_parser.extract_pages(pdf_bytes)
                    return pages, hashlib.sha256(pdf_bytes).hexdigest()

                pages, file_hash, _cache_hit = self._edition_content_cache.get_or_create(
                    physical_source_id,
                    external_id,
                    download_and_extract,
                )
                if not any(str(page.get("text") or "").strip() for page in pages):
                    raise ValueError("OCR_REQUIRED")

                with database_write_lock:
                    try:
                        self._repository.ensure_source(adapter.get_source_info())
                        edition = self._repository.ensure_edition(physical_source_id, metadata)
                        self._commit_pending()
                    except Exception:
                        self._rollback_pending()
                        raise
                edition_cache[str(edition.id)] = (pages, file_hash)

                matching_names: set[str] = set()
                for page in pages:
                    normalized_page = normalize_name(str(page.get("text") or ""))
                    if not normalized_page:
                        continue
                    for _task, name, normalized_name in normalized_items:
                        if normalized_name in normalized_page:
                            matching_names.add(name)

                for name in matching_names:
                    saved_count += self._process_candidate(
                        search_id=search_id,
                        person_name=name,
                        source_code=source_code,
                        adapter=adapter,
                        raw_result=raw_result,
                        edition_cache=edition_cache,
                    )
            except _SearchCancelled:
                raise
            except Exception as exc:
                failures.append(f"edição {external_id}: {exc}")

            self._repository.update_search_task(
                search_id,
                sentinel_person_id,
                source_code,
                status="RUNNING",
                total_candidates=total_candidates,
                processed_candidates=candidate_index,
            )
            self._repository.update_search(
                search_id,
                status="RUNNING",
                total_editions=total_candidates,
                total_results=saved_count,
                progress_percentage=self._source_progress(
                    min(99, int((candidate_index / max(1, total_candidates)) * 99)),
                    progress_start,
                    progress_end,
                ),
            )
            if candidate_index == total_candidates or candidate_index % 5 == 0:
                self._repository.update_search_source(
                    search_id,
                    source_code,
                    status="RUNNING",
                    verification_status="FULL_RUNNING",
                    verification_processed=candidate_index,
                    verification_total=total_candidates,
                    verification_message=(
                        f"Conferindo edição oficial {candidate_index} de {total_candidates}."
                    ),
                )

        if failures:
            message = (
                f"A conferência previdenciária ficou incompleta em {len(failures)} "
                f"de {total_candidates} edições. Primeiro erro: {failures[0]}"
            )
            self._repository.update_search_source(
                search_id,
                source_code,
                status="RUNNING",
                verification_status="INCOMPLETE",
                verification_processed=total_candidates - len(failures),
                verification_total=total_candidates,
                verification_message=message,
            )
            raise RuntimeError(message)

        for task, _name, _normalized_name in normalized_items:
            self._repository.update_search_task(
                search_id,
                str(task.person_id),
                source_code,
                status="COMPLETED",
                error_type=None,
                error_message=None,
                total_candidates=total_candidates,
                processed_candidates=total_candidates,
            )

        self._repository.update_search_source(
            search_id,
            source_code,
            status="RUNNING",
            verification_status="COMPLETED",
            verification_processed=total_candidates,
            verification_total=total_candidates,
            verification_message=(
                f"Conferência concluída nas {total_candidates} edições oficiais do período."
            ),
        )

        return saved_count, edition_keys

    def _prefetch_candidate_batch(
        self,
        *,
        source_code: str,
        physical_source_id: str,
        candidates: list[dict[str, object]],
    ) -> dict[str, Exception]:
        if not self._edition_content_cache.enabled or len(candidates) < 2:
            return {}

        unique_candidates: dict[str, dict[str, object]] = {}
        metadata_adapter = get_adapter(source_code)
        for candidate in candidates:
            metadata = metadata_adapter.normalize_metadata(candidate)
            external_id = str(metadata.get("edition_id") or "").strip()
            if external_id:
                unique_candidates.setdefault(external_id, candidate)

        errors: dict[str, Exception] = {}
        max_workers = min(
            max(1, settings.search_edition_workers),
            len(unique_candidates),
        )
        if max_workers <= 1:
            return errors

        # Repositórios injetados são usados pelos testes e integrações legadas.
        # O aplicativo real separa rede (threads) de PyMuPDF (processos), pois o
        # PyMuPDF não oferece segurança para processamento paralelo em threads.
        if not self._owns_repository:
            def prefetch(external_id: str) -> None:
                adapter = get_adapter(source_code)

                def download_and_extract() -> tuple[list[dict[str, Any]], str]:
                    pdf_bytes = adapter.download_edition(external_id)
                    if self._cancel_event is not None and self._cancel_event.is_set():
                        raise _SearchCancelled
                    pages = PDFParser().extract_pages(pdf_bytes)
                    return pages, hashlib.sha256(pdf_bytes).hexdigest()

                self._edition_content_cache.get_or_create(
                    physical_source_id,
                    external_id,
                    download_and_extract,
                )

            with ThreadPoolExecutor(
                max_workers=max_workers,
                thread_name_prefix="webcash-edition",
            ) as executor:
                futures = {
                    executor.submit(prefetch, external_id): external_id
                    for external_id in unique_candidates
                }
                for future in as_completed(futures):
                    external_id = futures[future]
                    try:
                        future.result()
                    except Exception as exc:
                        errors[external_id] = exc
            return errors

        missing_ids = [
            external_id
            for external_id in unique_candidates
            if self._edition_content_cache.get(physical_source_id, external_id) is None
        ]
        if not missing_ids:
            return errors

        def download(external_id: str) -> bytes:
            adapter = get_adapter(source_code)
            pdf_bytes = adapter.download_edition(external_id)
            if self._cancel_event is not None and self._cancel_event.is_set():
                raise _SearchCancelled
            return pdf_bytes

        downloaded: dict[str, bytes] = {}
        with ThreadPoolExecutor(
            max_workers=min(max_workers, len(missing_ids)),
            thread_name_prefix="webcash-download",
        ) as executor:
            futures = {
                executor.submit(download, external_id): external_id
                for external_id in missing_ids
            }
            for future in as_completed(futures):
                external_id = futures[future]
                try:
                    downloaded[external_id] = future.result()
                except Exception as exc:
                    errors[external_id] = exc

        if not downloaded:
            return errors

        pdf_workers = min(
            max(1, settings.search_pdf_workers),
            len(downloaded),
        )
        if pdf_workers == 1:
            for external_id, pdf_bytes in downloaded.items():
                try:
                    pages, file_hash = extract_pages_and_hash(pdf_bytes)
                    self._edition_content_cache.put(
                        physical_source_id,
                        external_id,
                        pages,
                        file_hash,
                    )
                except Exception as exc:
                    errors[external_id] = exc
            return errors

        with ProcessPoolExecutor(
            max_workers=pdf_workers,
        ) as executor:
            futures = {
                executor.submit(extract_pages_and_hash, pdf_bytes): external_id
                for external_id, pdf_bytes in downloaded.items()
            }
            for future in as_completed(futures):
                external_id = futures[future]
                try:
                    pages, file_hash = future.result()
                    self._edition_content_cache.put(
                        physical_source_id,
                        external_id,
                        pages,
                        file_hash,
                    )
                except Exception as exc:
                    errors[external_id] = exc
        return errors

    def _prepare_discovery_batch(
        self,
        *,
        source_code: str,
        physical_source_id: str,
        work_items: list[tuple[Any | None, str]],
        start_date: datetime,
        end_date: datetime,
        discovery_cache: dict[
            tuple[str, str, str, str],
            list[dict[str, object]] | Exception,
        ],
    ) -> None:
        missing: dict[tuple[str, str, str, str], str] = {}
        for _task, name in work_items:
            key = self._discovery_key(physical_source_id, name, start_date, end_date)
            if key in discovery_cache:
                continue
            if not name:
                discovery_cache[key] = ValueError("Nome da etapa de pesquisa não encontrado")
                continue
            missing[key] = name

        if not missing:
            return

        def discover(name: str) -> list[dict[str, object]]:
            adapter = get_adapter(source_code)
            return discover_candidates(adapter, name, start_date, end_date)

        max_workers = min(max(1, settings.search_discovery_workers), len(missing))
        if max_workers == 1:
            for key, name in missing.items():
                try:
                    discovery_cache[key] = discover(name)
                except Exception as exc:
                    discovery_cache[key] = exc
            return

        with ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="webcash-discovery",
        ) as executor:
            futures = {
                executor.submit(discover, name): key
                for key, name in missing.items()
            }
            for future in as_completed(futures):
                key = futures[future]
                try:
                    discovery_cache[key] = future.result()
                except Exception as exc:
                    discovery_cache[key] = exc

    @staticmethod
    def _discovery_key(
        physical_source_id: str,
        name: str,
        start_date: datetime,
        end_date: datetime,
    ) -> tuple[str, str, str, str]:
        return (
            physical_source_id,
            normalize_name(name),
            start_date.date().isoformat(),
            end_date.date().isoformat(),
        )

    @staticmethod
    def _overall_progress(
        processed_tasks: int,
        total_tasks: int,
        *,
        discovery_complete: bool,
        candidate_index: int = 0,
        candidate_count: int = 0,
    ) -> int:
        safe_total = max(1, total_tasks)
        candidate_fraction = (
            min(1.0, candidate_index / max(1, candidate_count))
            if candidate_count > 0
            else 0.0
        )
        completed_fraction = min(
            1.0,
            (processed_tasks + candidate_fraction) / safe_total,
        )
        if discovery_complete:
            return min(95, max(5, int(5 + (completed_fraction * 90))))
        return min(94, max(2, int(2 + (completed_fraction * 93))))

    @staticmethod
    def _source_progress(phase: int, progress_start: int, progress_end: int) -> int:
        """Converte o avanço interno de uma fonte para a faixa total da pesquisa."""
        safe_start = max(0, min(99, int(progress_start)))
        safe_end = max(safe_start, min(99, int(progress_end)))
        safe_phase = max(0, min(100, int(phase)))
        return safe_start + int(((safe_end - safe_start) * safe_phase) / 100)

    def _cancel_requested(self, search_id: str) -> bool:
        if self._cancel_event is not None and self._cancel_event.is_set():
            return True
        checker = getattr(self._repository, "is_cancel_requested", None)
        return bool(checker(search_id)) if callable(checker) else False

    def _mark_cancelled(self, search_id: str) -> None:
        finalizer = getattr(self._repository, "finalize_search_cancel", None)
        if callable(finalizer):
            finalizer(search_id)
            return
        task_getter = getattr(self._repository, "get_search_tasks", None)
        task_updater = getattr(self._repository, "update_search_task", None)
        if callable(task_getter) and callable(task_updater):
            for task in task_getter(search_id):
                if str(task.status) == "RUNNING":
                    task_updater(
                        search_id,
                        str(task.person_id),
                        str(task.source_id),
                        status="CANCELLED",
                    )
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
        matching_pages: set[int] | None = None,
    ) -> int:
        metadata = adapter.normalize_metadata(raw_result)
        external_edition_id = metadata.get("edition_id")
        if not external_edition_id:
            raise SourceStructureChangedError("Resultado sem identificador de edição")

        physical_source_id = get_physical_source_id(source_code)
        with database_write_lock:
            try:
                self._repository.ensure_source(adapter.get_source_info())
                edition = self._repository.ensure_edition(physical_source_id, metadata)
                # Downloads and PDF parsing must never keep a database write open.
                self._commit_pending()
            except Exception:
                self._rollback_pending()
                raise

        if self._cancel_requested(search_id):
            raise _SearchCancelled

        cache_key = edition.id
        if cache_key not in edition_cache:
            def download_and_extract() -> tuple[list[dict[str, Any]], str]:
                pdf_bytes = adapter.download_edition(str(external_edition_id))
                if self._cancel_requested(search_id):
                    raise _SearchCancelled
                extracted_pages = self._pdf_parser.extract_pages(pdf_bytes)
                if self._cancel_requested(search_id):
                    raise _SearchCancelled
                return extracted_pages, hashlib.sha256(pdf_bytes).hexdigest()

            pages, file_hash, _cache_hit = self._edition_content_cache.get_or_create(
                physical_source_id,
                str(external_edition_id),
                download_and_extract,
            )
            if not any(str(page.get("text") or "").strip() for page in pages):
                raise ValueError("OCR_REQUIRED")
            edition_cache[cache_key] = (pages, file_hash)

        pages, file_hash = edition_cache[cache_key]
        saved_count = 0
        normalized_person = normalize_name(person_name)

        for page in pages:
            if self._cancel_requested(search_id):
                raise _SearchCancelled
            page_number_value = int(page.get("page") or 0)
            if matching_pages is not None and page_number_value not in matching_pages:
                continue
            page_text = str(page.get("text") or "")
            excerpts = self._find_excerpts(page_text, normalized_person)
            if not excerpts:
                continue

            classified_excerpts: list[tuple[int, str, str, str]] = []
            person_classifier = getattr(
                self._classification,
                "classify_with_effect_for_person",
                None,
            )
            for candidate_excerpt in excerpts:
                if callable(person_classifier):
                    category, act_effect = person_classifier(
                        candidate_excerpt,
                        person_name,
                    )
                else:
                    category, act_effect = self._classification.classify_with_effect(
                        candidate_excerpt
                    )
                if not self._classification.is_relevant(category):
                    continue
                if not category_allowed_for_scope(source_code, category):
                    continue
                death_priority = int(
                    category in {"DEATH", "BENEFICIARY_DEATH"}
                )
                classified_excerpts.append(
                    (death_priority, candidate_excerpt, category, act_effect)
                )

            if not classified_excerpts:
                continue
            _, excerpt, category, act_effect = max(
                classified_excerpts,
                key=lambda item: item[0],
            )

            page_number = str(page.get("page") or "")
            source_url = str(metadata.get("file_url") or metadata.get("original_url") or "")
            found_name = extract_found_name(excerpt, person_name)
            normalized_found_name = normalize_name(found_name)
            match_type, similarity = self._name_matching.match(person_name, found_name)
            if match_type == "NO_MATCH":
                found_name = person_name
                normalized_found_name = normalized_person
                match_type = "NORMALIZED"
                similarity = 1.0

            with database_write_lock:
                try:
                    if self._cancel_requested(search_id):
                        raise _SearchCancelled
                    publication = self._repository.ensure_publication(
                        edition_id=edition.id,
                        page=page_number,
                        excerpt=excerpt,
                        original_url=source_url,
                        category=category,
                    )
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
                    self._commit_pending()
                except Exception:
                    self._rollback_pending()
                    raise
            saved_count += 1

        return saved_count

    @staticmethod
    def _find_excerpt(page_text: str, normalized_person: str) -> str | None:
        excerpts = SearchService._find_excerpts(page_text, normalized_person)
        return excerpts[0] if excerpts else None

    @staticmethod
    def _find_excerpts(page_text: str, normalized_person: str) -> list[str]:
        lines = [" ".join(line.split()) for line in page_text.splitlines() if line.strip()]
        if not lines:
            return []

        # Localiza todas as ocorrências do nome, preferindo o menor conjunto de
        # linhas. Assim, um ato de óbito não é ignorado só porque o nome apareceu
        # antes na mesma página em outro contexto.
        anchors: list[tuple[int, int]] = []
        for block_size in range(1, 5):
            for start_index in range(len(lines)):
                end_index = start_index + block_size - 1
                if end_index >= len(lines):
                    continue
                block = "\n".join(lines[start_index : end_index + 1])
                if normalized_person not in normalize_name(block):
                    continue
                if any(
                    start_index <= existing_end and end_index >= existing_start
                    for existing_start, existing_end in anchors
                ):
                    continue
                anchors.append((start_index, end_index))

        if not anchors:
            return []
        anchors.sort()

        def is_row_number(index: int) -> bool:
            return bool(re.fullmatch(r"\d{1,4}", lines[index]))

        def is_registration(index: int) -> bool:
            compact = re.sub(r"\s+", "", lines[index])
            return bool(re.fullmatch(r"\d{4,}(?:[/.-]\d+)?", compact))

        def is_act_heading(index: int) -> bool:
            normalized_line = normalize_text(lines[index])
            return bool(
                re.match(
                    r"^(?:PORTARIA|ATO(?:\s|$)|DECRETO|RESOLUCAO|EDITAL|"
                    r"INSTRUCAO\s+NORMATIVA|DESPACHO)\b",
                    normalized_line,
                )
            )

        excerpts: list[str] = []
        for anchor_start, anchor_end in anchors:
            # Em tabelas, procura o início do registro atual: número sequencial
            # seguido pela matrícula, terminando antes do próximo registro.
            record_start: int | None = None
            for index in range(anchor_start, max(-1, anchor_start - 8), -1):
                if (
                    index + 1 < len(lines)
                    and is_row_number(index)
                    and is_registration(index + 1)
                ):
                    record_start = index
                    break

            if record_start is not None:
                record_end = min(len(lines), anchor_end + 10)
                for index in range(
                    anchor_end + 1,
                    min(len(lines) - 1, anchor_end + 20),
                ):
                    if is_row_number(index) and is_registration(index + 1):
                        record_end = index
                        break
                excerpt = "\n".join(lines[record_start:record_end])[:2500]
            else:
                # Em atos corridos, usa o cabeçalho da própria portaria e para
                # antes do próximo ato. Isso alcança conclusões que aparecem
                # várias linhas depois do nome, sem misturar outra publicação.
                start = max(0, anchor_start - 5)
                act_start: int | None = None
                for index in range(anchor_start, max(-1, anchor_start - 50), -1):
                    if is_act_heading(index):
                        act_start = index
                        start = index
                        break

                end = min(len(lines), anchor_end + 7)
                if act_start is not None:
                    end = min(len(lines), anchor_end + 50)
                    for index in range(anchor_end + 1, end):
                        if is_act_heading(index):
                            end = index
                            break
                excerpt = "\n".join(lines[start:end])[:2500]

            if excerpt not in excerpts:
                excerpts.append(excerpt)
        return excerpts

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
