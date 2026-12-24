from collections.abc import Callable

from typethon import inout


class Node:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.links: list[int] = [0]

    def __repr__(self) -> str:
        return guarded(self.name, lambda: self.name + ", ".join([NODES[i].name for i in self.links]))


def guarded(name: str, made: Callable[[], str]) -> str:
    return made() if name else "..."


NODES = [Node("first")]


def grow(node: inout[Node]) -> None:
    node.links.append(0)
    print(node)


def main() -> None:
    global NODES
    grow(NODES[0])


if __name__ == "__main__":
    main()
