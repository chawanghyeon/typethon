from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


class Item:
    def __init__(self, n: int) -> None:
        self.n: int = n


class Last(Item):
    pass


@dataclass
class Box(Generic[T]):
    v: T


def labels(items: list[Item]) -> list[str]:
    return [type(i).__name__ for i in items]
