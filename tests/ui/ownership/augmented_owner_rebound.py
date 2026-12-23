from dataclasses import dataclass


@dataclass
class Node:
    n: int


class Holder:
    def __init__(self) -> None:
        self.node = Node(1)
        self.text = "a"

    def renew(self) -> int:
        self.node = Node(10)
        return 1

    def rewrite(self) -> str:
        self.text += "b"
        return "c"

    def add(self) -> None:
        self.node.n += self.renew()

    def write(self) -> None:
        self.text += self.rewrite()


def main() -> None:
    held = Holder()
    held.add()
    held.write()
    print(held.node, held.text)


if __name__ == "__main__":
    main()
