from typethon import inout
from typing import Self
import copy
from dataclasses import dataclass


@dataclass
class Item:
    tags: list[str]


class Desk:
    def __init__(self) -> None:
        self.stack: list[int] = [1, 2]
        self.items: list[Item] = [Item(["a"])]

    def reset(self: inout[Self]) -> int:
        self.stack = []
        return 5

    def show(self: inout[Self], item: Item) -> None:
        self.items.append(Item(["b"]))
        print(item.tags, len(self.items))

    def replaced(self: inout[Self]) -> None:
        self.stack.append(self.reset())

    def changed(self: inout[Self]) -> None:
        self.show(self.items[0])


def main() -> None:
    desk = Desk()
    desk.replaced()
    desk.changed()
    print(desk.stack)


if __name__ == "__main__":
    main()
