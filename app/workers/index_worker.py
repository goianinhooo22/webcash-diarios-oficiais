from app.services.indexing_service import IndexingService


class IndexWorker:
    def __init__(self) -> None:
        self.service = IndexingService()
