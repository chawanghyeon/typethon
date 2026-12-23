from typing import Self

from typethon import inout


class Bag:
    def __init__(self) -> None:
        self.items: list[int] = []

    def add(self: inout[Self], x: int) -> int:
        self.items.append(x)
        return len(self.items)


def make() -> Bag:
    return Bag()


def main() -> None:
    print(Bag().add(3), make().add(4))


if __name__ == "__main__":
    main()
