from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Link:
    item: str
    after: Link | None = None


@dataclass
class Chain:
    head: Link | None = None
    size: int = 0

    def push(self: inout[Self], item: own[str]) -> None:
        old, self.head = self.head, None
        self.head = Link(item, old)
        self.size += 1

    def pop(self: inout[Self]) -> str:
        old, self.head = self.head, None
        if old is None:
            raise IndexError("pop from an empty chain")
        self.head, old.after = old.after, None
        self.size -= 1
        return old.item

    def nth(self, place: int) -> str:
        node, skip = self.head, place
        while node is not None:
            if skip == 0:
                return node.item
            node, skip = node.after, skip - 1
        raise IndexError(str(place))


def main() -> None:
    c = Chain()
    for w in ("a", "b", "c"):
        c.push(w)
    print(c.nth(0), c.nth(2), c.pop(), c.pop(), c)


if __name__ == "__main__":
    main()
