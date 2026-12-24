class Node:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.links: list[int] = []

    def __repr__(self) -> str:
        return self.name + "".join(NODES[i].name for i in self.links)


NODES = [Node("zero")]


def main() -> None:
    global NODES
    NODES.append(Node("first"))
    NODES[0].links.append(0)
    for node in NODES:
        print(node)
    print(NODES[0])


if __name__ == "__main__":
    main()
