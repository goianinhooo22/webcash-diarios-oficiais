from app.database.models.source import Source
from app.database.repositories.base_repository import BaseRepository


class SourceRepository(BaseRepository[Source]):
    def __init__(self) -> None:
        super().__init__(Source)
