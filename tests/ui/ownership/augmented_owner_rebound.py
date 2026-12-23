from typethon import inout
from typing import Self
from dataclasses import dataclass


@dataclass
class Node:
    n: int


class Holder:
    def __init__(self) -> None:
        self.node: Node = Node(1)
        self.text: str = "a"

    def renew(self: inout[Self]) -> int:
        self.node = Node(10)
        return 1

    def rewrite(self: inout[Self]) -> str:
        self.text += "b"
        return "c"

    def add(self: inout[Self]) -> None:
        self.node.n += self.renew()

    def write(self: inout[Self]) -> None:
        self.text += self.rewrite()


def main() -> None:
    held = Holder()
    held.add()
    held.write()
    print(held.node, held.text)


if __name__ == "__main__":
    main()
