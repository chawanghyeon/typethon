from typing import Self

from typethon import inout


class Node:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.children = {}
        self.marks = set()
        self.notes = []


class Tree:
    def __init__(self) -> None:
        self.nodes: dict[int, Node] = {0: Node("root")}

    def find(self, path: str) -> int:
        number = 0
        for part in path.split("/"):
            number = self.nodes[number].children[part]
        return number

    def add(self: inout[Self], parent: int, name: str) -> int:
        number = len(self.nodes)
        self.nodes[number] = Node(name)
        self.nodes[parent].children[name] = number
        self.nodes[number].notes.append(f"{name} is {number}")
        return number

    def marked(self, number: int) -> bool:
        return (number, 1) in self.nodes[number].marks


def main() -> None:
    tree = Tree()
    usr = tree.add(0, "usr")
    tree.add(usr, "bin")
    print(tree.find("usr/bin"), tree.marked(usr), tree.nodes[2].notes)


if __name__ == "__main__":
    main()
