class Node:
    def __init__(self, n: int) -> None:
        self.n: int = n
        self.left: Node | None = None
        self.right: Node | None = None


def main() -> None:
    top = Node(1)
    top.left = Node(2)
    left, right, top.left, top.right = top.left, top.right, None, None
    print(left is None, right is None, top.left is None)


if __name__ == "__main__":
    main()
