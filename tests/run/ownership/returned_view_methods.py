import copy
from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Item:
    id: int
    name: str
    score: int


class Repo:
    def __init__(self) -> None:
        self.items: dict[int, Item] = {}

    def add(self: inout[Self], item: own[Item]) -> None:
        self.items[item.id] = item

    def top(self, n: int) -> list[Item]:
        found = [i for i in self.items.values()]
        found.sort(key=lambda i: i.score)
        found.reverse()
        return copy.deepcopy(found[:n])

    def named(self, q: str | None) -> list[Item]:
        return copy.deepcopy([i for i in self.items.values() if q is None or q in i.name])

    def list(self, q: str | None, limit: int, offset: int) -> tuple[list[Item], int]:
        found = [i for i in self.items.values() if q is None or q in i.name]
        found.sort(key=lambda i: i.score)
        return copy.deepcopy(found[offset : offset + limit]), len(found)


def show(items: list[Item]) -> str:
    return ",".join(i.name for i in items)


def main() -> None:
    repo = Repo()
    repo.add(Item(1, "pen", 5))
    repo.add(Item(2, "cup", 9))
    repo.add(Item(3, "pencil", 2))
    repo.add(Item(4, "bag", 7))
    first, total = repo.list(None, 2, 0)
    print(show(first), total)
    second, count = repo.list("pen", 5, 0)
    print(show(second), count)
    third, empty = repo.list("zzz", 5, 0)
    print(show(third), empty)
    beyond, size = repo.list(None, 3, 10)
    print(len(beyond), size)
    print(show(repo.top(2)), len(repo.named("c")))
    for item in repo.named(None):
        print(item.id)
    repo.add(Item(5, "lamp", 1))
    print(len(repo.items))


if __name__ == "__main__":
    main()
