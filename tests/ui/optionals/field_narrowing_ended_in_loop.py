from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Node:
    label: str


@dataclass
class Holder:
    first: Node | None

    def drop_first(self: inout[Self]) -> None:
        self.first = None


def main() -> None:
    h = Holder(Node("a"))
    n = 0
    if h.first is not None:
        while n < 2:
            print(h.first.label)
            h.drop_first()
            n += 1


if __name__ == "__main__":
    main()
