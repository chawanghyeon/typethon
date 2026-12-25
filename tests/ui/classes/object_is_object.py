class Node:
    def __init__(self, name: str) -> None:
        self.name: str = name


def same(a: Node, b: Node) -> bool:
    return a is b


def main() -> None:
    node = Node("a")
    print(same(node, node))


if __name__ == "__main__":
    main()
