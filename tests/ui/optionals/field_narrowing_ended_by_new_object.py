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
    if h.first is not None:
        h = Holder(None)
        print(h.first.label)


if __name__ == "__main__":
    main()
