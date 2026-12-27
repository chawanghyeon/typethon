from collections.abc import Callable
from typing import Generic, TypeVar

from typethon import own

T = TypeVar("T")
U = TypeVar("U")


class Box(Generic[T]):
    def __init__(self, item: own[T]) -> None:
        self.item: T = item

    def map(self, f: Callable[[T], U]) -> U:
        return f(self.item)

    def both(self, f: Callable[[T], U], other: own[U]) -> tuple[U, U]:
        return f(self.item), other


class Row(Box[list[U]]):
    def size(self) -> int:
        return len(self.item)


class Same(Box[U]):
    pass


def main() -> None:
    row = Row([1, 2, 3])
    print(row.size(), row.map(lambda xs: f"<{xs[0]}>"))
    print(row.both(lambda xs: len(xs) * 1.5, 0.5))
    same = Same(4)
    print(same.map(lambda n: "n" * n), same.both(lambda n: [n], [9]))


if __name__ == "__main__":
    main()
