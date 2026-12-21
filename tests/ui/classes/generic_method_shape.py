from collections.abc import Sequence
from typing import Self, TypeVar

from typethon import inout

T = TypeVar("T")


class Holder:
    def __init__(self, first: T) -> None:
        self.size = 1


class Maker:
    def __init__(self) -> None:
        self.size = 0

    def make(self) -> T:
        return self.make()


class Filler:
    def __init__(self) -> None:
        self.size = 0

    def fill(self: inout[Self], items: inout[Sequence[int]]) -> None:
        self.size = len(items)


def main() -> None:
    print(Maker().size, Filler().size)


if __name__ == "__main__":
    main()
