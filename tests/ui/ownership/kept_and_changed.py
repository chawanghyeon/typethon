from typing import Self

from typethon import inout


class Item:
    def __init__(self, name: str) -> None:
        self.name: str = name
        self.uses: int = 0


class Pool:
    def __init__(self) -> None:
        self.items: list[Item] = []

    def put(self: inout[Self], item: inout[Item]) -> None:
        item.uses += 1
        self.items.append(item)

    def take_back(self: inout[Self], item: Item) -> None:
        item.uses += 10
        self.items.append(item)


def main() -> None:
    pool = Pool()
    pool.put(Item("a"))
    pool.take_back(Item("b"))
    print([(i.name, i.uses) for i in pool.items])


if __name__ == "__main__":
    main()
