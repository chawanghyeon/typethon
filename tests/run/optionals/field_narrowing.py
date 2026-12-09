from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Tag:
    text: str
    note: str | None


@dataclass
class Node:
    label: str
    tag: Tag | None

    def size(self) -> int:
        if self.tag is None:
            return 1
        return 1 + len(self.tag.text)

    def last(self) -> str:
        if self.tag is not None and self.tag.note is not None:
            return self.tag.note
        return self.label if self.tag is None else self.tag.text


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    radius: float


@dataclass
class Holder:
    first: Node | None
    shape: Shape
    count: int

    def drop_first(self: inout[Self]) -> None:
        self.first = None

    def describe(self) -> str:
        if isinstance(self.shape, Circle):
            return f"{self.shape.name} r={self.shape.radius}"
        return self.shape.name


def relabel(h: inout[Holder], label: str) -> None:
    if h.first is None:
        return
    h.first.label = label
    h.count += 1


def head(h: Holder) -> str:
    assert h.first is not None
    return h.first.label


def main() -> None:
    chain = Node("a", Tag("bc", "note"))
    print(chain.size(), chain.last(), Node("x", Tag("y", None)).last(), Node("z", None).last())
    h = Holder(Node("one", None), Circle("disc", 2.0), 0)
    relabel(h, "uno")
    print(head(h), h.count, h.describe())
    if h.first is not None:
        print(h.first.label, h.first.size())
        h.drop_first()
        print(h.first is None)
    h.first = Node("two", None)
    while h.first is not None and h.count < 3:
        h.first.label += "!"
        h.count += 1
    print(h.first)
    n = len(h.first.label) if h.first is not None else -1
    print(n, Holder(None, Shape("plain"), 0).describe())


if __name__ == "__main__":
    main()
