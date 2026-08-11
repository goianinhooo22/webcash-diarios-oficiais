from abc import ABC, abstractmethod


class AIProvider(ABC):
    @abstractmethod
    def analyze(self, text: str) -> dict[str, object]:
        raise NotImplementedError
