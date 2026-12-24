from __future__ import annotations


class Node:
    def __init__(self, parent: Node | None, name: str) -> None:
        self.depth: int = 0 if parent is None else parent.depth + 1
        self.name: str = name


class Container:
    kind: str
    place: int

    def __init__(self, kind: str) -> None:
        self.kind = kind
        self.place = 3


class Group(Container):
    def __init__(self, parser: Parser, title: str) -> None:
        Container.__init__(self, parser.kind)
        self.parser: int = parser.place
        self.title: str = title


class Parser(Container):
    def __init__(self, kind: str) -> None:
        Container.__init__(self, kind)
        self.name: str = kind + "!"


def main() -> None:
    a = Node(None, "a")
    b = Node(a, "b")
    print(b.depth, b.name)
    p = Parser("k")
    g = Group(p, "t")
    print(g.kind, g.parser, g.title, p.name)


if __name__ == "__main__":
    main()
