import copy
from dataclasses import dataclass


@dataclass
class Item:
    name: str
    size: int


def find(items: list[Item], name: str) -> Item | None:
    return next((i for i in items if i.name == name), None)


def main() -> None:
    items = [Item("a", 1), Item("b", 2)]
    print(find(items, "a"))
    hit = next(copy.deepcopy(i) for i in items if i.size > 1)
    print(hit)
    f = 2.0
    print("%x" % f)
    it = iter(items)


if __name__ == "__main__":
    main()
