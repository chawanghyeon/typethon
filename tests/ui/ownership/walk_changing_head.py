from typethon import inout
from dataclasses import dataclass


@dataclass
class Node:
    value: int
    after: "Node | None" = None


def bad(head: inout[Node]) -> int:
    node = head
    while node.after is not None:
        head.value += 1
        node = node.after
        node.value += 1
    return node.value


def bad2(node: inout[Node]) -> None:
    first = node
    while node.after is not None:
        node = node.after
        node.value += 1
        first.after = None
        node.value += 1


def main() -> None:
    head = Node(1, Node(2, Node(3)))
    print(bad(head))
    bad2(head)
    print(head)


if __name__ == "__main__":
    main()
