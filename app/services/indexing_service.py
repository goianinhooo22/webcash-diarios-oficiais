class IndexingService:
    def __init__(self) -> None:
        self.indexed_editions: list[str] = []

    def index_edition(self, edition_id: str) -> str:
        if edition_id not in self.indexed_editions:
            self.indexed_editions.append(edition_id)
        return edition_id
