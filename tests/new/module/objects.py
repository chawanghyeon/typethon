from typing import Self

from typethon import inout
from dataclasses import dataclass, field

import tinypkg


@dataclass
class Point:
    """A point."""

    x: int
    y: float = 1.5
    tags: list[str] = field(default_factory=list)

    def moved(self, by: int) -> "Point":
        return Point(self.x + by, self.y)

    def move(self: inout[Self], by: int = 1) -> None:
        self.x += by

    @property
    def double(self) -> int:
        return self.x * 2

    @staticmethod
    def origin() -> "Point":
        return Point(0, 0.0)


@dataclass(frozen=True, order=True)
class Key:
    a: int
    b: str


class Counter:
    def __init__(self, start: int = 0) -> None:
        self.n: int = start
        self.last: Point | None = None

    def add(self: inout[Self], p: Point) -> int:
        self.n += p.x
        self.last = Point(p.x, p.y)
        return self.n

    def __len__(self) -> int:
        return self.n

    def __add__(self, other: "Counter") -> "Counter":
        return Counter(self.n + other.n)


def total(ps: list[Point]) -> int:
    return sum(p.x for p in ps)


def shown(p: Point) -> str:
    return repr(p)


def names() -> None:
    print(tinypkg.names(Point(1)))
    print(tinypkg.name_of(Key))
