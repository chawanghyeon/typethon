from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from typethon import inout

STORED: int = 0


class Frame:
    def __init__(self, left: int) -> None:
        self.edge: int = left
        self.names: list[str] = ["frame"]

    @property
    def left(self) -> int:
        return self.edge

    @left.setter
    def left(self: inout[Self], value: int) -> None:
        global STORED
        STORED += 1
        self.edge = max(value, 0)

    @property
    def items(self) -> str:
        return ",".join(self.names)

    @items.setter
    def items(self: inout[Self], value: str) -> None:
        self.names.append(value)


@dataclass
class Node:
    value: int
    left: Node | None = None
    right: Node | None = None


class Queue:
    def __init__(self) -> None:
        self.items: list[str] = []

    def drained(self: inout[Self]) -> list[str]:
        old, self.items = self.items, []
        return old


def invert(node: inout[Node]) -> None:
    node.left, node.right = node.right, node.left
    if node.left is not None:
        invert(node.left)
    if node.right is not None:
        invert(node.right)


def shown(node: Node | None) -> str:
    return "." if node is None else f"({shown(node.left)}{node.value}{shown(node.right)})"


def halves(n: int) -> tuple[int, int]:
    return n // 2, n - n // 2


def main() -> None:
    tree = Node(1, Node(2, Node(3)), Node(4))
    invert(tree)
    print(shown(tree))
    queue = Queue()
    queue.items += ["a", "b"]
    print(queue.drained(), queue.items)
    frame, other = Frame(3), Frame(8)
    frame.left, other.left = other.left, frame.left
    print(frame.left, other.left)
    frame.left, seen = -5, STORED
    print(frame.left, seen, STORED)
    low, frame.left = halves(9)
    frame.left, frame.items = frame.left + 1, f"was {frame.left}"
    print(low, frame.left, frame.items)


if __name__ == "__main__":
    main()
