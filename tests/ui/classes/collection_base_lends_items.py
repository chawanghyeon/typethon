from collections.abc import MutableSequence
from typing import Self

from typethon import borrow, inout, own


class Rows(MutableSequence[list[int]]):
    def __init__(self) -> None:
        self.data: list[list[int]] = []

    def __getitem__(self, index: int) -> borrow[list[int]]:
        return self.data[index]

    def __setitem__(self: inout[Self], index: int, value: own[list[int]]) -> None:
        self.data[index] = value

    def __delitem__(self: inout[Self], index: int) -> None:
        del self.data[index]

    def insert(self: inout[Self], index: int, value: own[list[int]]) -> None:
        self.data.insert(index, value)

    def __len__(self) -> int:
        return len(self.data)


def main() -> None:
    rows = Rows()
    rows.append([1])
    print(len(rows))


if __name__ == "__main__":
    main()
