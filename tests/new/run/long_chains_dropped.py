from dataclasses import dataclass

from typethon import own


@dataclass
class Node:
    value: int
    next: "Node | None"


@dataclass
class Tree:
    name: str
    children: list["Tree"]


class Link:
    def __init__(self, n: int, rest: own["Link | None"]) -> None:
        self.n: int = n
        self.rest: Link | None = rest

    def __del__(self) -> None:
        if self.n % 50 == 0:
            print("gone", self.n)


def chain(n: int) -> Node | None:
    head: Node | None = None
    for i in range(n):
        head = Node(i, head)
    return head


def nested(n: int) -> Tree:
    top = Tree("leaf", [])
    for i in range(n):
        above = Tree(str(i), [])
        above.children.append(top)
        top = above
    return top


def links(n: int) -> None:
    last: Link | None = None
    for i in range(n):
        last = Link(i, last)
    print("made", last is not None)


def main() -> None:
    head = chain(1000000)
    if head is not None:
        print(head.value)
    top = nested(300000)
    print(top.name, len(top.children))
    links(250)
    print("end")


if __name__ == "__main__":
    main()
