from collections.abc import Iterator
from typing import Self

from typethon import borrow, inout


class Alone:
    def __init__(self) -> None:
        self.n: int = 0

    def __iter__(self) -> Self:
        return self


class Yields:
    def __init__(self) -> None:
        self.n: int = 0

    def __iter__(self) -> Self:
        return self

    def __next__(self) -> Iterator[int]:
        yield self.n


class Lends:
    def __init__(self) -> None:
        self.rows: list[list[int]] = [[1]]

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> borrow[list[int]]:
        return self.rows[0]


def main() -> None:
    print(Alone().n, Yields().n, len(Lends().rows))


if __name__ == "__main__":
    main()
