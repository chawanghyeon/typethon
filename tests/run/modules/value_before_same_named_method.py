class Node:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.level: int = len(name)


NODES: list[Node] = [Node("root")]


class View:
    def __init__(self, number: int) -> None:
        self.number: int = number

    @property
    def name(self) -> str:
        return NODES[self.number].name

    def level(self) -> int:
        return NODES[self.number].level


def main() -> None:
    view = View(0)
    print(view.name, view.level())


if __name__ == "__main__":
    main()
