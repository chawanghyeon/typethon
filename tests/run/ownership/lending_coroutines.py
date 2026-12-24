import asyncio
from dataclasses import dataclass, field
from typing import Self

from typethon import borrow, inout


@dataclass
class Item:
    name: str
    price: float
    tags: list[str] = field(default_factory=list)


class Store:
    def __init__(self) -> None:
        self.rows: dict[int, Item] = {}

    async def add(self: inout[Self], key: int, name: str) -> borrow[Item]:
        item = Item(name, 1.0, [name])
        self.rows[key] = item
        item = self.rows[key]
        return item

    async def get(self, key: int) -> borrow[Item | None]:
        await asyncio.sleep(0)
        return self.rows.get(key)

    async def need(self, key: int) -> borrow[Item]:
        if key not in self.rows:
            raise KeyError(key)
        return self.rows[key]

    async def tags(self, key: int) -> borrow[list[str]]:
        return self.rows[key].tags


store = Store()


async def describe(key: int) -> str:
    found = await store.get(key)
    if found is None:
        return "missing " + str(key)
    return found.name + " " + str(found.price) + " " + str(len(found.tags))


async def renamed(key: int, name: str) -> str:
    global store
    item = await store.need(key)
    item.name = name
    item.tags.append("renamed")
    return item.name + str(len(item.tags))


async def copied(key: int) -> Item:
    item = await store.need(key)
    made = Item(item.name, item.price)
    await asyncio.sleep(0)
    return made


async def main() -> None:
    global store
    first = await store.add(1, "pen")
    print(first.name, first.price)
    first.price = 2.5
    print(await describe(1), await describe(2))
    print(await renamed(1, "pencil"))
    tags = await store.tags(1)
    print(tags, len(tags))
    print(await copied(1))
    try:
        await store.need(7)
    except KeyError as e:
        print("KeyError", e)
    print((await store.need(1)).name)


if __name__ == "__main__":
    asyncio.run(main())
