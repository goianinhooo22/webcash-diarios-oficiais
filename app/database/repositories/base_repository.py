from typing import Generic, TypeVar

T = TypeVar("T")


class BaseRepository(Generic[T]):
    def __init__(self, model_class: type[T]) -> None:
        self.model_class = model_class
