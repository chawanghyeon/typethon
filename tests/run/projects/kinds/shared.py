from enum import Enum
from typing import NamedTuple, TypeVar

T = TypeVar("T")

LIMIT = 3


class Color(Enum):
    RED = 1
    BLUE = 2


class Point(NamedTuple):
    x: int
    y: int = 0


class Missing(Exception):
    pass


def first(xs: list[T]) -> T:
    return xs[0]
