from app.services.search_service import SearchService


class SearchWorker:
    def __init__(self) -> None:
        self.service = SearchService()
