from typethon import borrow
from typethon import inout
from typing import Self
import asyncio
from dataclasses import dataclass


@dataclass
class Item:
    name: str
    price: float


class Store:
    def __init__(self) -> None:
        self.rows: dict[int, Item] = {}

    async def get(self, key: int) -> borrow[Item]:
        return self.rows[key]

    async def drop(self: inout[Self], key: int) -> None:
        self.rows.pop(key)


store = Store()


async def remove(key: int) -> None:
    global store
    await store.drop(key)


async def main() -> None:
    task = asyncio.create_task(remove(1))
    item = await store.get(1)
    await asyncio.sleep(0)
    print(item.name)
    await task


if __name__ == "__main__":
    asyncio.run(main())
