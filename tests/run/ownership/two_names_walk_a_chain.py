from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Link:
    item: str
    after: Link | None = None


@dataclass
class Chain:
    head: Link | None = None

    def nth(self, place: int) -> str:
        node, skip = self.head, place
        while node is not None:
            if skip == 0:
                return node.item
            skip -= 1
            node = node.after
        raise IndexError(str(place))

    def second(self, place: int) -> str:
        node, skip = self.head, place
        while node is not None:
            if skip == 0:
                return node.item
            node, skip = node.after, skip - 1
        raise IndexError(str(place))

    def third(self, place: int) -> str:
        node, skip = self.head, place % 7
        if node is not None:
            return node.item * skip
        return ""


def main() -> None:
    c = Chain(Link("a", Link("b")))
    print(c.nth(0), c.nth(1), c.second(1), c.third(8))


if __name__ == "__main__":
    main()
