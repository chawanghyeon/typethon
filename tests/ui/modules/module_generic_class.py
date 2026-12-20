from dataclasses import dataclass
from typing import Generic, TypeVar

T = TypeVar("T")


@dataclass
class Box(Generic[T]):
    value: T


def total(values: list[int]) -> int:
    boxes = [Box(v) for v in values]
    return sum(b.value for b in boxes)


def boxed(value: int) -> Box[int]:
    return Box(value)
