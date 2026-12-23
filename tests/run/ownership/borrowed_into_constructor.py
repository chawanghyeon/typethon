import copy
from dataclasses import dataclass

from typethon import borrow


@dataclass
class Item:
    name: str
    sizes: list[int]


@dataclass
class Page:
    items: list[Item]
    total: int


@dataclass
class Holder:
    item: Item


class Repo:
    def __init__(self) -> None:
        self.rows: dict[str, Item] = {}

    def listed(self) -> list[Item]:
        return copy.deepcopy([i for i in self.rows.values() if i.sizes])

    def get(self, name: str) -> borrow[Item]:
        return self.rows[name]


def main() -> None:
    repo = Repo()
    for i in range(4):
        repo.rows[f"k{i}"] = Item(f"n{i}", [i] * i)
    items = repo.listed()
    print(Page(items=items, total=len(items)))
    print(Page(repo.listed(), 1).items[0].name)
    item = repo.get("k2")
    print(Holder(item), Holder(repo.rows["k1"]))
    print(repo.get("k2"))


if __name__ == "__main__":
    main()
