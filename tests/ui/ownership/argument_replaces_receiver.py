import copy
from dataclasses import dataclass


@dataclass
class Item:
    tags: list[str]


class Desk:
    def __init__(self) -> None:
        self.stack = [1, 2]
        self.items = [Item(["a"])]

    def reset(self) -> int:
        self.stack = []
        return 5

    def show(self, item: Item) -> None:
        self.items.append(Item(["b"]))
        print(item.tags, len(self.items))

    def replaced(self) -> None:
        self.stack.append(self.reset())

    def changed(self) -> None:
        self.show(self.items[0])


def main() -> None:
    desk = Desk()
    desk.replaced()
    desk.changed()
    print(desk.stack)


if __name__ == "__main__":
    main()
