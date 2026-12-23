from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Node:
    label: str
    children: list["Node"]

    def size(self) -> int:
        return 1 + sum(c.size() for c in self.children)

    def render(self) -> str:
        return self.label + "(" + " ".join(c.render() for c in self.children) + ")"


@dataclass
class Leaf(Node):
    weight: int = 1

    def size(self) -> int:
        return self.weight

    def render(self) -> str:
        return f"{self.label}:{self.weight}"


@dataclass
class Tagged(Leaf):
    tag: str = ""

    def render(self) -> str:
        return f"#{self.tag} " + super().render()


class Holder:
    def __init__(self, first: own[Node | None]) -> None:
        self.first: Node | None = first
        self.count: int = 0

    def take(self: inout[Self], node: own[Node]) -> None:
        self.first = node
        self.count += 1


def pick(flag: bool) -> Node:
    if flag:
        return Leaf("l", [], 5)
    return Node("n", [Leaf("x", []), Tagged("y", [], 2, "t")])


def most(leaves: list[Leaf]) -> int:
    return max(leaf.size() for leaf in leaves)


def grow(node: inout[Node]) -> None:
    node.children.append(Leaf("new", [], 3))
    node.label = node.label.upper()


def main() -> None:
    tree = Node("root", [Leaf("a", [], 2), Node("b", [Leaf("c", []), Tagged("d", [], 4, "hot")]), Tagged("e", [])])
    print(tree.size(), tree.render())
    print(f"{tree.children[0]}", str(tree.children[2]))
    leaves: list[Leaf] = [Leaf("p", [], 7), Tagged("q", [], 9, "z")]
    print(most(leaves), [leaf.render() for leaf in leaves])
    nodes: list[Node] = [pick(True), pick(False)]
    nodes.append(leaves.pop())
    print([n.size() for n in nodes], nodes[2].render(), len(leaves))
    h = Holder(None)
    print(h.first)
    h.take(Tagged("w", [], 1, "k"))
    h.take(Node("v", []))
    print(h.first is None, h.first, h.count)
    grow(tree.children[1])
    grow(tree)
    print(tree.render(), tree.children[1] == tree.children[1], tree.children[0] == Leaf("a", [], 2))
    table: dict[str, Node] = {"one": Leaf("o", []), "two": Node("t", [])}
    table["one"].label = "changed"
    gone = table.pop("two")
    print(table, gone, pick(True) if len(table) > 1 else pick(False))


if __name__ == "__main__":
    main()
