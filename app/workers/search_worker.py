import logging

from app.services.search_service import SearchService


logger = logging.getLogger(__name__)


class SearchWorker:
    def run(self, search_id: str) -> None:
        try:
            with SearchService() as service:
                service.process_search(search_id)
        except Exception:  # pragma: no cover - last-resort worker guard
            logger.exception("Background search %s failed", search_id)


def run_search(search_id: str) -> None:
    SearchWorker().run(search_id)
