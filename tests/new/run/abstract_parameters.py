import asyncio
import copy
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Generic, TypeVar

from typethon import borrow, own

T = TypeVar("T")
U = TypeVar("U")


@dataclass
class Point:
    x: int


class Shelf:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def shown(self, value: T, show: Callable[[T], str]) -> str:
        return f"{self.name}: {show(value)}"

    @staticmethod
    def pick(a: T, b: T, left: bool) -> borrow[T]:
        return a if left else b


class Loud(Shelf):
    def shown(self, value: T, show: Callable[[T], str]) -> str:
        return show(value).upper()


@dataclass
class Box(Generic[T]):
    value: T

    def map(self, f: Callable[[T], U]) -> "Box[U]":
        return Box(f(self.value))


def total(points: Iterable[Point]) -> int:
    return sum(p.x for p in points)


def last(points: Sequence[Point]) -> borrow[Point]:
    return points[-1]


def joined(words: Iterable[str] = ("q", "r")) -> str:
    return "+".join(words)


def lookup(table: Mapping[str, int], key: str) -> int:
    return table.get(key, -1)


def grown(xs: Sequence[T], x: own[T]) -> list[T]:
    return [*copy.deepcopy(xs), x]


def running(xs: Sequence[int]) -> Iterator[int]:
    so_far = 0
    for x in xs:
        so_far += x
        yield so_far


def pairs() -> list[tuple[str, list[int]]]:
    return [("a", [1]), ("b", [2])]


def points() -> list[Point]:
    return [Point(1), Point(2), Point(3)]


async def later(xs: Sequence[T], fill: T) -> borrow[T]:
    await asyncio.sleep(0)
    return xs[0] if len(xs) > 0 else fill


def described(shelf: Shelf) -> str:
    return shelf.shown(7, lambda n: f"n{n}") + shelf.shown("s", lambda s: s + "!")


async def main() -> None:
    table = {"a": Point(1), "b": Point(2)}
    print(total(table.values()), total((Point(3), Point(4))), total([]), last((Point(5), Point(6))))
    print(joined(), joined({"k": 1}), joined("xyz"), joined(table), joined(["one"]))
    print(lookup({"a": 1}, "a"), lookup({}, "b"), grown([], 1), grown([2.5], 3.0), grown((1, 2), 3))
    print(list(running(range(4))), list(running((5, 6))))
    held: dict[str, list[int]] = {}
    for key, value in pairs():
        held[key] = value
    held["a"].append(9)
    kept: list[Point] = []
    for point in points():
        if point.x == 3:
            break
        point.x += 10
        kept.append(point)
    print(held, kept, [v for _, v in pairs()], [p for p in points() if p.x > 1])
    print(described(Shelf("m")), described(Loud("l")))
    print(Shelf.pick(1, 2, True), Shelf.pick("l", "r", False), Box(20).map(lambda n: f"<{n}>"))
    print(await later(["x"], "y"), await later([], 9))


if __name__ == "__main__":
    asyncio.run(main())
