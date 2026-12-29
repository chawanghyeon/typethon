from __future__ import annotations


class Node:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.parent: Node | None = None
        self.children: list[Node] = []

    def add(self, child: Node) -> None:
        child.parent = self
        self.children.append(child)


def main() -> None:
    root, leaf = Node("root"), Node("leaf")
    root.add(leaf)
    print(leaf.parent.name if leaf.parent else "-")


if __name__ == "__main__":
    main()
