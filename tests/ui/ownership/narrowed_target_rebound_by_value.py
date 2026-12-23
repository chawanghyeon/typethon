from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Node:
    value: int
    next: Node | None


def main() -> None:
    n = Node(1, Node(2, None))
    if n.next is not None:
        n.next.value = (n := Node(3, None)).value
    print(n)


if __name__ == "__main__":
    main()
