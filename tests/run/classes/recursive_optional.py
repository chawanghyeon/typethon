import copy
from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Node:
    value: int
    next: "Node | None"

    def total(self) -> int:
        if self.next is None:
            return self.value
        return self.value + self.next.total()

    def push(self: inout[Self], value: int) -> None:
        if self.next is None:
            self.next = Node(value, None)
        else:
            self.next.push(value)


@dataclass
class Tree:
    label: str
    left: "Tree | None"
    right: "Tree | None"

    def depth(self) -> int:
        d = 0
        if self.left is not None:
            d = max(d, self.left.depth())
        if self.right is not None:
            d = max(d, self.right.depth())
        return d + 1


@dataclass
class Person:
    name: str
    team: "Team | None"


@dataclass
class Team:
    title: str
    lead: Person | None


def build(n: int) -> Node | None:
    head: Node | None = None
    for i in range(n):
        head = Node(i, head)
    return head


def labels(t: Tree | None, out: inout[list[str]]) -> None:
    if t is None:
        return
    labels(t.left, out)
    out.append(t.label)
    labels(t.right, out)


def take(n: own[Node | None]) -> int:
    if n is None:
        return -1
    rest = n.next
    return n.value + (0 if rest is None else rest.value)


def main() -> None:
    chain = build(4)
    if chain is not None:
        print(chain.total(), chain)
        chain.push(10)
        print(chain.total())
        twin = copy.deepcopy(chain)
        twin.value = 99
        print(twin == chain, chain.next == twin.next)
    tree = Tree("b", Tree("a", None, None), Tree("d", Tree("c", None, None), None))
    root: Tree | None = copy.deepcopy(tree)
    out: list[str] = []
    labels(root, out)
    print(out, tree.depth())
    p = Person("ann", Team("core", Person("bob", None)))
    if p.team is not None and p.team.lead is not None:
        print(p.team.lead.name, p)
    nodes: dict[str, Node] = {"a": Node(1, Node(2, None))}
    print(nodes["a"], take(build(3)), take(None))


if __name__ == "__main__":
    main()
