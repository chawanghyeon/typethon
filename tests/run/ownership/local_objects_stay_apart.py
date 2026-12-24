from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Node:
    n: int
    next: Node | None = None


KEPT: list[Node] = []


def chain(n: int) -> Node:
    head = Node(n)
    if n > 0:
        head.next = chain(n - 1)
    if head.next is not None and head.next.n == 1:
        head.next.next = None
    return head


def keep(n: int) -> int:
    global KEPT
    made = chain(n)
    made.next = None
    KEPT.append(made)
    made = KEPT[-1]
    made.n += 1
    return made.n


def main() -> None:
    node = chain(3)
    if node.next is not None:
        print(keep(2))
        node.next.n += keep(4)
        print(node.next.n)
    print(node)
    print(KEPT)


if __name__ == "__main__":
    main()
