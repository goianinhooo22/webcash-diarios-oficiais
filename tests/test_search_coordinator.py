from __future__ import annotations

from threading import Event, Lock
import time
from types import SimpleNamespace

from app.services.search_coordinator import SearchCoordinator


def _wait_until(predicate, timeout: float = 2.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def test_different_searches_run_at_the_same_time() -> None:
    release = Event()
    both_started = Event()
    started: list[str] = []
    lock = Lock()

    class FakeService:
        def __init__(self, _cancel_event):
            pass

        def run_search(self, search_id: str):
            with lock:
                started.append(search_id)
                if len(started) == 2:
                    both_started.set()
            release.wait(2)

        def ensure_terminal(self, _search_id: str):
            return None

        def close(self):
            return None

    coordinator = SearchCoordinator(
        max_workers=2,
        service_factory=lambda event: FakeService(event),
    )
    try:
        assert coordinator.submit("search-one") is True
        assert coordinator.submit("search-two") is True
        assert both_started.wait(1)
        assert set(started) == {"search-one", "search-two"}
    finally:
        release.set()
        coordinator.shutdown()


def test_failure_in_one_search_does_not_stop_another() -> None:
    completed: list[str] = []
    failed: list[str] = []

    class FakeService:
        def __init__(self, _cancel_event):
            pass

        def run_search(self, search_id: str):
            if search_id == "search-bad":
                raise RuntimeError("source failed")
            completed.append(search_id)

        def ensure_terminal(self, _search_id: str):
            return None

        def fail_search(self, search_id: str, _exc: Exception):
            failed.append(search_id)

        def close(self):
            return None

    coordinator = SearchCoordinator(
        max_workers=2,
        service_factory=lambda event: FakeService(event),
    )
    try:
        assert coordinator.submit("search-bad") is True
        assert coordinator.submit("search-good") is True
        assert _wait_until(lambda: not coordinator.is_running("search-bad"))
        assert _wait_until(lambda: not coordinator.is_running("search-good"))
        assert failed == ["search-bad"]
        assert completed == ["search-good"]
    finally:
        coordinator.shutdown()


def test_queued_search_cancellation_reaches_terminal_state_immediately() -> None:
    release = Event()
    first_started = Event()
    statuses = {
        "search-running": "RUNNING",
        "search-queued": "PENDING",
    }

    class FakeService:
        def __init__(self, cancel_event):
            self.cancel_event = cancel_event

        def run_search(self, search_id: str):
            if search_id == "search-running":
                first_started.set()
                release.wait(2)

        def ensure_terminal(self, _search_id: str):
            return None

        def get_search(self, search_id: str):
            status = statuses.get(search_id)
            return SimpleNamespace(status=status) if status is not None else None

        def request_cancel(self, search_id: str):
            statuses[search_id] = "CANCEL_REQUESTED"

        def finalize_cancel(self, search_id: str):
            statuses[search_id] = "CANCELLED"

        def close(self):
            return None

    coordinator = SearchCoordinator(
        max_workers=1,
        service_factory=lambda event: FakeService(event),
    )
    try:
        assert coordinator.submit("search-running") is True
        assert first_started.wait(1)
        assert coordinator.submit("search-queued") is True

        status = coordinator.request_cancel("search-queued")

        assert status == "CANCELLED"
        assert statuses["search-queued"] == "CANCELLED"
        assert statuses["search-running"] == "RUNNING"
    finally:
        release.set()
        coordinator.shutdown()
