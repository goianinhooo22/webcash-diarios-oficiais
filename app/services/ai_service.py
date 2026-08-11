from app.ai.base import AIProvider
from app.ai.disabled_provider import DisabledProvider


class AIService:
    def __init__(self, provider: AIProvider | None = None) -> None:
        self.provider = provider or DisabledProvider()

    def analyze(self, text: str) -> dict[str, object]:
        return self.provider.analyze(text)
