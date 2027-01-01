from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass

from typethon import inout


@dataclass
class Point:
    x: int
    y: int = 0


class Shelf:
    def __init__(self, names: list[str]) -> None:
        self.names: list[str] = names.copy()

    def __iter__(self) -> Iterator[str]:
        for name in self.names:
            yield name

    def longer(self, than: int = 1) -> Iterator[str]:
        for name in self.names:
            if len(name) > than:
                yield name

    def add(self: inout["Shelf"], name: str) -> None:
        self.names.append(name)


def count(n: int, step: int = 1) -> Iterator[int]:
    """Counts up to n."""
    for i in range(0, n, step):
        yield i


def words(text: str) -> Iterator[str]:
    try:
        for word in text.split():
            yield word
    finally:
        print("closed")


def total(numbers: list[int]) -> Generator[int, None, int]:
    done = 0
    for n in numbers:
        done += n
        yield done
    return done


def points(n: int) -> Iterator[Point]:
    for i in range(n):
        yield Point(i, i * i)


def pairs(table: dict[str, int]) -> Iterator[tuple[str, int]]:
    for key, value in table.items():
        yield key, value


def moved(start: Point) -> Iterator[int]:
    yield start.x
    yield start.y


def divided(numbers: list[int]) -> Iterator[int]:
    for n in numbers:
        yield 10 // n


def stubborn() -> Iterator[str]:
    while True:
        try:
            yield "here"
        except ValueError as error:
            print("caught", error)


def never_closed() -> Iterator[int]:
    try:
        yield 1
    except GeneratorExit:
        yield 2


def chained(n: int) -> Iterator[int]:
    yield from count(n)
    yield from (i * 10 for i in range(n))


def calling(again: Callable[[int], int]) -> Iterator[int]:
    for i in range(3):
        yield again(i)
