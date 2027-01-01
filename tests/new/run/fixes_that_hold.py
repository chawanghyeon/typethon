from collections.abc import Generator
from typethon import inout
from copy import deepcopy
import copy
from typing import Protocol, Self


class Shape:
    def area(self) -> float:
        raise NotImplementedError

    def doubled(self) -> float:
        return self.area() * 2.0


class Square(Shape):
    def __init__(self, side: float) -> None:
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side


class Store(Protocol):
    def put(self: inout[Self], key: str) -> None: ...


class Memory:
    def __init__(self) -> None:
        self.keys: list[str] = []

    def put(self: inout[Self], key: str) -> None:
        self.keys.append(key)


class Gauge:
    def __init__(self, start: int) -> None:
        self.level: float = float(start)
        self.seen: dict[str, tuple[str | None, int | None]] = {}

    def warm(self: inout[Self], by: float) -> None:
        self.level += by
        self.seen["a"] = (None, 1)
        self.seen["b"] = ("q", None)


def ends(names: list[str], suffixes: tuple[str, ...] = (".py",)) -> list[str]:
    return [name for name in names if name.endswith(suffixes)]


def until(xs: list[int], limit: int) -> Generator[int, None, int | None]:
    for x in xs:
        if x > limit:
            return x
        yield x
    return None


def spread(rows: list[list[int]], copy: bool) -> list[list[int]]:
    return [*deepcopy(rows), [1]] if copy else []


def saved(store: inout[Store]) -> None:
    store.put("a")


def main() -> None:
    print(Square(2.0).doubled(), ends(["a.py", "b.txt"]), ends(["c.md"], (".md", ".txt")))
    print(list(until([1, 2, 9, 3], 5)), spread([[2]], True))
    gauge = Gauge(3)
    gauge.warm(0.5)
    print(gauge.level, gauge.seen)
    memory = Memory()
    saved(memory)
    print(memory.keys)


if __name__ == "__main__":
    main()
