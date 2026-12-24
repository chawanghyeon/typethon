from collections.abc import Iterable, Iterator
from typing import Generic, Self, TypeVar

from typethon import inout, own

T = TypeVar("T")


class Countdown(Iterator[int]):
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __next__(self: inout[Self]) -> int:
        if self.n == 0:
            raise StopIteration
        self.n -= 1
        return self.n


class Drain(Iterator[T], Generic[T]):
    def __init__(self, items: own[list[T]]) -> None:
        self.items: list[T] = items

    def __next__(self: inout[Self]) -> T:
        if not self.items:
            raise StopIteration
        return self.items.pop()


class Row(Iterable[str]):
    def __init__(self, text: str) -> None:
        self.cells: list[str] = text.split(",")

    def __iter__(self) -> Iterator[str]:
        yield from self.cells


def main() -> None:
    for n in Countdown(3):
        print(n)
    left = Countdown(2)
    print(next(left), next(left), next(left, -1))
    print(list(Drain([1, 2, 3])), sorted(Drain(["b", "a"])))
    print([cell.upper() for cell in Row("a,b")], ",".join(Row("x,y")))


if __name__ == "__main__":
    main()
