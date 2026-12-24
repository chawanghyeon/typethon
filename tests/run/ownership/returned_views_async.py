import asyncio
import copy
from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Item:
    id: int
    name: str
    created: int


class Repo:
    def __init__(self) -> None:
        self._items: dict[int, Item] = {}

    async def add(self: inout[Self], item: own[Item]) -> None:
        self._items[item.id] = item

    async def list(self, q: str | None, limit: int, offset: int) -> tuple[list[Item], int]:
        found = [i for i in self._items.values() if q is None or q.lower() in i.name.lower()]
        found.sort(key=lambda i: i.created)
        return copy.deepcopy(found[offset : offset + limit]), len(found)


repo = Repo()


async def page(q: str | None, limit: int, offset: int) -> str:
    items, total = await repo.list(q, limit, offset)
    names = [i.name for i in items]
    return str(total) + ":" + ",".join(names)


async def main() -> None:
    global repo
    await repo.add(Item(1, "Pen", 30))
    await repo.add(Item(2, "cup", 10))
    await repo.add(Item(3, "pencil", 20))
    print(await page(None, 2, 0))
    print(await page("PEN", 5, 0))
    print(await page("pen", 1, 1))
    print(await page("none", 5, 0))
    await repo.add(Item(4, "pad", 5))
    print(await page(None, 10, 0))


if __name__ == "__main__":
    asyncio.run(main())
