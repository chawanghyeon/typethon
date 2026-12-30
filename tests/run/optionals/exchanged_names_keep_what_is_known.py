from typethon import inout, own


class Node:
    def __init__(self, n: int) -> None:
        self.n: int = n
        self.left: Node | None = None
        self.right: Node | None = None


def merge(a: own[Node | None], b: own[Node | None]) -> Node | None:
    if a is None or b is None:
        return b if a is None else a
    if b.n < a.n:
        a, b = b, a
    rest, a.right = a.right, None
    a.right = merge(rest, b)
    a.left, a.right = a.right, a.left
    return a


def order(x: int | None, y: int | None) -> int:
    if x is None or y is None:
        return 0
    if x > y:
        x, y = y, x
    return y - x


def turn(node: inout[Node]) -> int:
    if node.left is not None and node.right is not None:
        node.left, node.right = node.right, node.left
        return node.left.n * 10 + node.right.n
    if node.left is not None:
        node.left, node.right = node.right, node.left
        return node.right.n
    return 0


def main() -> None:
    root: Node | None = None
    for n in [5, 3, 8, 1, 9, 2]:
        root = merge(root, Node(n))
    if root is not None:
        print(root.n, turn(root), turn(root))
    while root is not None:
        print(root.n)
        left, root.left = root.left, None
        right, root.right = root.right, None
        root = merge(left, right)
    print(order(5, 3), order(3, 5), order(None, 2))


if __name__ == "__main__":
    main()
