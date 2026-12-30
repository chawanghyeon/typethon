from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import inout, own

K = TypeVar("K")
T = TypeVar("T")


@dataclass
class Pair(Generic[K, T]):
    key: K
    value: T
    note: str = "-"


@dataclass
class Named(Pair[str, T]):
    size: int = 0


class Box(Generic[T]):
    def __init__(self, items: own[list[T]]) -> None:
        self.items: list[T] = items

    @classmethod
    def of(cls, item: own[T]) -> "Box[T]":
        return cls([item])

    @staticmethod
    def blank(n: int) -> list[T]:
        return []


class Count:
    def __init__(self) -> None:
        self.n: int = 0

    def __iadd__(self: inout[Self], k: int) -> Self:
        if k == 0:
            return self
        self.n += k
        return self


def main() -> None:
    print(Pair(1, "one"), Pair("k", value=[1], note="n"), Pair[str, int]("a", 2))
    print(Box.of(5).items, Box.of("a").items, Box[int].blank(3), Box[str](["x"]).items)
    count = Count()
    count += 3
    count += 0
    print(count.n)
    print(dict.fromkeys(["a", "b"]), dict.fromkeys(range(3), 0), dict.fromkeys("aab", "z"))


if __name__ == "__main__":
    main()
