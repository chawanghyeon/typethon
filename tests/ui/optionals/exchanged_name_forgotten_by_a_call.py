from typethon import inout


class Node:
    def __init__(self, n: int) -> None:
        self.n: int = n
        self.left: Node | None = None
        self.right: Node | None = None


def clear(node: inout[Node]) -> None:
    node.left = None


def one(node: inout[Node]) -> int:
    if node.left is not None:
        clear(node)
        node.left, node.right = node.right, node.left
        return node.right.n
    return 0


def two(node: inout[Node]) -> int:
    if node.left is not None and node.right is not None:
        node.left, node.right = node.right, node.left
        clear(node)
        return node.left.n
    return 0


def main() -> None:
    node = Node(1)
    print(one(node), two(node))


if __name__ == "__main__":
    main()
