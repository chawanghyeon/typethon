from typing import Generic, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")


class Cell(Generic[T]):
    def __init__(self, first: own[T]) -> None:
        self.first: T = first
        self.spare: T | None = None

    def store(self: inout[Self], item: own[T]) -> None:
        self.spare = item

    def latest(self) -> borrow[T | None]:
        return self.spare


class Maybe(Cell[int | None]):
    def filled(self) -> bool:
        return self.first is not None


def main() -> None:
    cell = Maybe(None)
    print(cell.filled(), cell.latest())
    cell.store(4)
    print(cell.first, cell.latest())
    cell.store(None)
    print(cell.latest())


if __name__ == "__main__":
    main()
