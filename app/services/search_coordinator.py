from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
import logging
from threading import Event, RLock
from typing import Any, Callable

from app.core.config import settings
from app.services.search_service import SearchService


logger = logging.getLogger(__name__)


@dataclass
class _SearchJob:
    future: Future[Any]
    cancel_event: Event


class SearchCoordinator:
    """Runs each search as an isolated job outside the request lifecycle."""

    def __init__(
        self,
        *,
        max_workers: int | None = None,
        service_factory: Callable[[Event | None], Any] | None = None,
    ) -> None:
        self._max_workers = max(1, max_workers or settings.search_max_workers)
        self._service_factory = service_factory or (
            lambda cancel_event: SearchService(cancel_event=cancel_event)
        )
        self._lock = RLock()
        self._executor: ThreadPoolExecutor | None = None
        self._jobs: dict[str, _SearchJob] = {}

    def submit(self, search_id: str) -> bool:
        """Queue a search once. Different search IDs may run concurrently."""
        with self._lock:
            existing = self._jobs.get(search_id)
            if existing is not None and not existing.future.done():
                return False

            if self._executor is None:
                self._executor = ThreadPoolExecutor(
                    max_workers=self._max_workers,
                    thread_name_prefix="webcash-search",
                )

            cancel_event = Event()
            future = self._executor.submit(self._run_job, search_id, cancel_event)
            self._jobs[search_id] = _SearchJob(future=future, cancel_event=cancel_event)
            future.add_done_callback(
                lambda completed, job_id=search_id: self._remove_job(job_id, completed)
            )
            return True

    def request_cancel(self, search_id: str) -> str:
        """Cancel only the requested search without affecting other jobs."""
        with self._lock:
            job = self._jobs.get(search_id)
            if job is not None:
                job.cancel_event.set()

        service = self._service_factory(None)
        try:
            search = service.get_search(search_id)
            if search is None:
                raise ValueError("Pesquisa não encontrada")

            status = str(search.status)
            if status in {"PENDING", "RUNNING", "CANCEL_REQUESTED"}:
                service.request_cancel(search_id)

                # A queued future can be closed immediately. A running future is
                # finalized by its own worker at the next safe cancellation point.
                if job is None or job.future.cancel():
                    service.finalize_cancel(search_id)

            refreshed = service.get_search(search_id)
            return str(refreshed.status if refreshed is not None else status)
        finally:
            service.close()

    def is_running(self, search_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(search_id)
            return job is not None and not job.future.done()

    def running_count(self) -> int:
        with self._lock:
            return sum(not job.future.done() for job in self._jobs.values())

    def shutdown(self) -> None:
        with self._lock:
            jobs = list(self._jobs.values())
            executor = self._executor
            self._executor = None
            for job in jobs:
                job.cancel_event.set()

        if executor is not None:
            executor.shutdown(wait=False, cancel_futures=True)

    def _run_job(self, search_id: str, cancel_event: Event) -> None:
        service = self._service_factory(cancel_event)
        try:
            service.run_search(search_id)
            service.ensure_terminal(search_id)
        except Exception as exc:  # pragma: no cover - final safety boundary
            logger.exception("Isolated search job %s failed", search_id)
            try:
                service.fail_search(search_id, exc)
            except Exception:
                logger.exception("Could not persist failure for search job %s", search_id)
        finally:
            service.close()

    def _remove_job(self, search_id: str, future: Future[Any]) -> None:
        with self._lock:
            current = self._jobs.get(search_id)
            if current is not None and current.future is future:
                self._jobs.pop(search_id, None)


search_coordinator = SearchCoordinator()
