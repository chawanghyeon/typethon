class Node:
    def __init__(self, n: int) -> None:
        self.n: int = n
        self.left: Node | None = None
        self.right: Node | None = None


def main() -> None:
    top = Node(1)
    top.left = Node(2)
    top.right = Node(3)
    left, right, top.left, top.right = top.left, top.right, None, None
    print(top.left is None, top.right is None)
    left.n += 10
    print(left.n, right.n)
    top.left = right
    a, b, top.n, top.n = top.n, top.n, 5, 6
    print(a, b, top.n)


if __name__ == "__main__":
    main()
