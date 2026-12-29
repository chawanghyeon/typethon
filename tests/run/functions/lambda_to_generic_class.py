from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

from typethon import own

T = TypeVar("T")
K = TypeVar("K")


@dataclass(frozen=True)
class City:
    code: str
    size: int


class Index(Generic[K, T]):
    def __init__(self, items: list[T], key: Callable[[T], K]) -> None:
        self.table: dict[K, int] = {key(item): i for i, item in enumerate(items)}

    def place(self, key: K) -> int:
        return self.table[key]


class Cache(Generic[K, T]):
    def __init__(self, first: own[K], make: own[Callable[[K], T]]) -> None:
        self.make: Callable[[K], T] = make
        self.held: dict[K, T] = {first: make(first)}

    def value(self, key: K) -> T:
        return self.make(key)


@dataclass
class Pair(Generic[K, T]):
    left: K
    turn: Callable[[K], T]


def main() -> None:
    cities = [City("a", 1), City("b", 2)]
    index = Index(cities, lambda c: c.code)
    print(index.place("b"))
    by_size: Index[int, City] = Index(cities, lambda c: c.size)
    print(by_size.place(2), Index(cities, key=lambda c: (c.size, c.code)).place((1, "a")))
    names = Index([("x", 1), ("X", 2)], lambda p: p[0])
    print(names.place("X"), sorted(names.table.items()))
    more = 3
    cache = Cache(2, lambda n: "ab" * (n + more))
    print(cache.value(1), cache.held)
    pair = Pair("k", lambda k: [k, k])
    print(pair.turn(pair.left))


if __name__ == "__main__":
    main()
