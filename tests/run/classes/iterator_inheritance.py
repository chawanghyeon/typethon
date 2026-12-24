from typing import Generic, Self, TypeVar

from typethon import inout, own

T = TypeVar("T")


class Counter:
    def __init__(self, stop: int) -> None:
        self.at: int = 0
        self.stop: int = stop

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> int:
        if self.at >= self.stop:
            raise StopIteration
        self.at += 1
        return self.at


class Squares(Counter):
    def __next__(self: inout[Self]) -> int:
        n = super().__next__()
        return n * n


class Drain(Generic[T]):
    def __init__(self, items: own[list[T]]) -> None:
        self.items: list[T] = items

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> T:
        if not self.items:
            raise StopIteration
        return self.items.pop()


def advance(counter: inout[Counter]) -> int:
    return next(counter)


def main() -> None:
    print(list(Squares(4)), max(Squares(3)))
    squares = Squares(3)
    print(next(squares), advance(squares), next(squares, -1), next(squares, -1))
    print(list(Drain([1, 2, 3])), list(Drain(["a", "b"])))
    rows = Drain([[1], [2, 3]])
    for row in rows:
        row.append(0)
        print(row)
    print(next(rows, None))


if __name__ == "__main__":
    main()
