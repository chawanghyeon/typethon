from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Node:
    value: int
    next: Node | None


def cut(n: inout[Node]) -> int:
    n.next = None
    return 5


def stored() -> None:
    n = Node(1, Node(2, None))
    if n.next is not None:
        n.next.value = cut(n)
    print(n)


def added() -> None:
    n = Node(1, Node(2, None))
    if n.next is not None:
        n.next.value += cut(n)
    print(n)


def main() -> None:
    stored()
    added()


if __name__ == "__main__":
    main()
