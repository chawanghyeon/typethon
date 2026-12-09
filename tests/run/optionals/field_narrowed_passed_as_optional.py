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


def touch(n: inout[Node | None]) -> None:
    if n is not None:
        n.label += "!"


def main() -> None:
    h = Holder(Node("a"))
    x: Node | None = Node("b")
    if h.first is not None:
        touch(h.first)
        print(h.first)
    if x is not None:
        print(x.label)
        touch(x)
    print(h.first, x)


if __name__ == "__main__":
    main()
