from __future__ import annotations

from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import inout, own

T = TypeVar("T")


@dataclass
class Part:
    names: list[str]


@dataclass
class Link:
    item: Part
    after: Link | None = None


@dataclass
class Chain:
    head: Link | None = None

    def pop(self: inout[Self]) -> Part:
        old, self.head = self.head, None
        if old is None:
            raise IndexError("pop from an empty chain")
        self.head, old.after = old.after, None
        return old.item

    def pop2(self: inout[Self]) -> Part:
        old, self.head = self.head, None
        if old is None:
            raise IndexError("pop from an empty chain")
        return old.item


def first(link: own[Link]) -> Part:
    return link.item


@dataclass
class GLink(Generic[T]):
    item: T
    after: GLink[T] | None = None


@dataclass
class GChain(Generic[T]):
    head: GLink[T] | None = None

    def push(self: inout[Self], item: own[T]) -> None:
        old, self.head = self.head, None
        self.head = GLink(item, old)

    def pop(self: inout[Self]) -> T:
        old, self.head = self.head, None
        if old is None:
            raise IndexError("pop from an empty chain")
        self.head, old.after = old.after, None
        return old.item


def names_of(x: own[Part | Link | None]) -> list[str]:
    if x is None:
        return []
    if isinstance(x, Part):
        return x.names
    x.item.names.append("!")
    return x.item.names


def drain(chain: inout[Chain]) -> list[Part]:
    out: list[Part] = []
    node, chain.head = chain.head, None
    while node is not None:
        after, node.after = node.after, None
        out.append(node.item)
        node = after
    return out


def main() -> None:
    c = Chain(Link(Part(["a"]), Link(Part(["b"]))))
    print(c.pop(), c, first(Link(Part(["z"]))))
    print(Chain(Link(Part(["q"]))).pop2())
    print(names_of(None), names_of(Part(["p"])), names_of(Link(Part(["l"]))))
    two = Chain(Link(Part(["a"]), Link(Part(["b"]))))
    print(drain(two), two)
    g: GChain[Part] = GChain()
    g.push(Part(["x"]))
    g.push(Part(["y"]))
    print(g.pop(), g.pop(), g)


if __name__ == "__main__":
    main()
