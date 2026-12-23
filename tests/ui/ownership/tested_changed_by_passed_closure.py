from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Node:
    n: int
    next: Node | None = None


def run(f: Callable[[], int]) -> int:
    return f()


def part_cut() -> None:
    node = Node(1, Node(2))

    def cut() -> int:
        node.next = None
        return 5

    if node.next is not None:
        node.next.n = run(cut)
    print(node)


def whole_cleared() -> None:
    node: Node | None = Node(1, Node(2))

    def clear() -> int:
        nonlocal node
        node = None
        return 5

    if node is not None:
        node.n = run(clear)


def augmented() -> None:
    node: Node | None = Node(1, Node(2))

    def clear() -> int:
        nonlocal node
        node = None
        return 5

    if node is not None:
        node.n += run(clear)


def main() -> None:
    part_cut()
    whole_cleared()
    augmented()


if __name__ == "__main__":
    main()
