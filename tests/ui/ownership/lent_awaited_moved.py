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


async def main() -> None:
    item = await store.get(1)
    other: list[Item] = []
    other.append(item)
    print(other)


if __name__ == "__main__":
    asyncio.run(main())
