from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass, field
from typing import Self

from typethon import borrow, inout


@dataclass
class Item:
    name: str
    n: int = 0


@dataclass
class Shelf:
    items: list[Item] = field(default_factory=list)

    def find(self, name: str) -> borrow[Item | None]:
        for item in self.items:
            if item.name == name:
                return item
        return None

    def first(self) -> borrow[Item]:
        return self.items[0]

    def counted(self: inout[Self], name: str) -> int:
        item = self.find(name)
        if item is None:
            return -1
        item.n += 1
        return item.n


@dataclass
class Room:
    shelves: dict[str, Shelf] = field(default_factory=dict)

    def shelf(self, key: str) -> borrow[Shelf]:
        return self.shelves[key]

    def top(self, key: str) -> borrow[Item]:
        return self.shelf(key).first()


SHOP = Room({"a": Shelf([Item("pen", 1)])})


def bump(item: inout[Item], by: int) -> None:
    item.n += by


def every(room: inout[Room]) -> None:
    for shelf in room.shelves.values():
        shelf.first().n += 10
        item = shelf.first()
        item.name += "!"


def larger(a: Item, b: Item) -> borrow[Item]:
    return a if a.n >= b.n else b


def counted_first(items: deque[Item]) -> int:
    return items[0].n


async def later(room: Room, key: str) -> borrow[Item]:
    await asyncio.sleep(0)
    return room.top(key)


async def main() -> None:
    global SHOP
    shelf = Shelf([Item("a"), Item("b", 4)])
    print(shelf.counted("a"), shelf.counted("b"), shelf.counted("c"), shelf)
    room = Room({"x": shelf, "y": Shelf([Item("z")])})
    room.top("x").n = 20
    bump(room.top("y"), 3)
    every(room)
    print(room)
    left, right = Item("left", 1), Item("right", 2)
    chosen = larger(left, right)
    chosen.n = 0
    larger(left, right).name = "larger"
    print(left, right)
    SHOP.top("a").n += 1
    pen = SHOP.shelf("a").find("pen")
    if pen is not None:
        bump(pen, 5)
    print(SHOP)
    waiting: deque[Item] = deque()
    waiting.append(Item("q"))
    waiting[0].n += 2
    print(counted_first(waiting), waiting)
    found = await later(room, "y")
    found.n -= 1
    print(room.top("y").n)


if __name__ == "__main__":
    asyncio.run(main())
