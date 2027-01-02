import abc
import collections.abc
import dataclasses as dc
import enum
import typing
from dataclasses import dataclass as data
from enum import Enum as Kinds
from typing import NamedTuple as Record

T = typing.TypeVar("T")


@dc.dataclass
class Point:
    x: int
    tags: list[str] = dc.field(default_factory=list)


@data(frozen=True)
class Key:
    name: str


class Color(enum.Enum):
    RED = enum.auto()
    BLUE = enum.auto()


class Size(Kinds):
    SMALL = "s"


class Pair(Record):
    a: int
    b: typing.Literal["x", "y"]


class Shape(abc.ABC):
    @abc.abstractmethod
    def area(self) -> int: ...


class Square(Shape):
    def area(self) -> int:
        return 4


def twice(f: collections.abc.Callable[[int], int], given: typing.Optional[int] = None) -> int:
    return f(f(given or 1))


def first(items: collections.abc.Sequence[T]) -> T:
    return items[0]


def main() -> None:
    enum = "a name of its own"
    print(Point(1), Key("k"), Color.BLUE, Color.RED.value, Size.SMALL, Pair(1, "x"), Square().area())
    print(twice(lambda n: n + 2), first([3, 4]), enum)


if __name__ == "__main__":
    main()
