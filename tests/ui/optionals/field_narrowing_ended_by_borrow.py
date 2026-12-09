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


@dataclass
class Outer:
    inner: Holder


def main() -> None:
    o = Outer(Holder(Node("a")))
    if o.inner.first is not None:
        b = o.inner
        b.first = None
        print(o.inner.first.label)


if __name__ == "__main__":
    main()
