from __future__ import annotations

from dataclasses import dataclass, field
from typing import Generic, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def area(self) -> float:
        return 0.0


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("square")
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side


@dataclass
class Node:
    label: str
    children: list[Node] = field(default_factory=list)
    parent: str | None = None


@dataclass
class Stack(Generic[T]):
    items: list[T] = field(default_factory=list)

    def push(self: inout[Self], item: own[T]) -> None:
        self.items.append(item)

    def peek(self) -> borrow[T]:
        return self.items[-1]


def first(rows: list[T]) -> borrow[T]:
    return rows[0]


def walk(node: Node, label: str) -> borrow[Node | None]:
    if node.label == label:
        return node
    for child in node.children:
        found = walk(child, label)
        if found is not None:
            return found
    return None


def biggest(shapes: list[Shape]) -> borrow[Shape]:
    top = shapes[0]
    for shape in shapes:
        if shape.area() > top.area():
            top = shape
    return top


def grid(rows: dict[str, list[list[int]]], key: str) -> borrow[list[int]]:
    return rows[key][0]


class Library:
    @staticmethod
    def pick(rows: list[Node], i: int) -> borrow[Node]:
        return rows[i]

    def __init__(self) -> None:
        self.root: Node = Node("root", [Node("a"), Node("b", [Node("c")])])

    def find(self, label: str) -> borrow[Node | None]:
        return walk(self.root, label)

    def top(self) -> borrow[Node]:
        return self.root


def rename(node: inout[Node], label: str) -> None:
    node.label = label


def main() -> None:
    lib = Library()
    c = lib.find("c")
    if c is not None:
        c.children.append(Node("d", [], "c"))
    found = lib.find("d")
    print(found, lib.find("zz") is None)
    for child in lib.top().children:
        print(child.label, len(child.children))
    rename(lib.top(), "top")
    print(lib.root.label, [n.label for n in lib.top().children])
    shapes: list[Shape] = [Shape("flat"), Square(3.0), Square(2.0)]
    print(biggest(shapes).area(), biggest(shapes).name)
    stack: Stack[Node] = Stack()
    stack.push(Node("one"))
    stack.push(Node("two"))
    stack.peek().label = "last"
    print(stack.peek().label, len(stack.items))
    nodes = [Node("x"), Node("y")]
    front = first(nodes)
    front.label = "front"
    print(nodes[0], first([1, 2]), first(["s"]))
    second = Library.pick(nodes, 1)
    second.children.append(Node("under"))
    print(nodes[1].children[0].label)
    rows = {"k": [[1, 2], [3]]}
    grid(rows, "k").append(9)
    print(rows, sum(grid(rows, "k")), max(first(nodes).label, "a"))
    if first(nodes) == Node("front") and Library.pick(nodes, 0).label:
        print(f"{first(nodes).label!r} {grid(rows, 'k')}")
    picked = first(nodes) if len(nodes) > 5 else Library.pick(nodes, 1)
    picked.label = "picked"
    print(nodes[1].label, (first(nodes) if nodes else nodes[1]).label)
    print(first(nodes) if len(nodes) > 1 else Library.pick(nodes, 1))


if __name__ == "__main__":
    main()
