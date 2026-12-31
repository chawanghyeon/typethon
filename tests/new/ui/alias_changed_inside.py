from typing import Self

from typethon import inout


class Item:
    def __init__(self, name: str | None) -> None:
        self.name: str | None = name

    def clear(self: inout[Self]) -> None:
        self.name = None


class Box:
    def __init__(self) -> None:
        self.item: Item = Item("a" * 30)
        self.many: dict[str, Item] = {"a": Item("b" * 40)}


def go(box: inout[Box]) -> None:
    other = box.item
    if box.item.name is not None:
        other.clear()
        print(len(box.item.name))


def main() -> None:
    box = Box()
    go(box)


if __name__ == "__main__":
    main()
