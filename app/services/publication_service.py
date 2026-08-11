class PublicationService:
    def __init__(self) -> None:
        self.publications: list[dict[str, object]] = []

    def create_publication(self, data: dict[str, object]) -> dict[str, object]:
        self.publications.append(data)
        return data
