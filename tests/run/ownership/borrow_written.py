from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Generic, Self, TypeVar

from typethon import borrow, inout, own

T = TypeVar("T")


@dataclass
class Item:
    name: str
    n: int = 0


@dataclass
class Shelf:
    items: list[Item]

    def find(self, name: str) -> borrow[Item | None]:
        for item in self.items:
            if item.name == name:
                return item
        return None

    @property
    def first(self) -> borrow[Item]:
        return self.items[0]

    def added(self: inout[Self], name: str) -> borrow[Self]:
        self.items.append(Item(name))
        return self

    def size(self) -> borrow[int]:
        return len(self.items)


class Base:
    def __init__(self) -> None:
        self.a: Item = Item("a")
        self.b: Item = Item("b")

    def pick(self, other: Item) -> borrow[Item]:
        return self.a


class Sub(Base):
    def pick(self, other: Item) -> borrow[Item]:
        return other


class Bag(Generic[T]):
    def __init__(self) -> None:
        self.held: list[T] = []

    def put(self: inout[Self], one: own[T]) -> None:
        self.held.append(one)

    def top(self) -> borrow[T]:
        return self.held[-1]


def last(xs: list[T]) -> borrow[T]:
    return xs[-1]


def through(shelf: Shelf) -> borrow[Item]:
    return shelf.first


async def later(shelf: Shelf) -> borrow[Item]:
    await asyncio.sleep(0)
    return shelf.first


async def main() -> None:
    shelf = Shelf([Item("x"), Item("y")])
    found = shelf.find("y")
    if found is not None:
        found.n = 4
    shelf.added("z").added("w").first.n += 1
    print(shelf, shelf.size())
    base: list[Base] = [Base(), Sub()]
    it = Item("it")
    for one in base:
        got = one.pick(it)
        got.n += 1
        print(got)
    print(it)
    bag: Bag[Item] = Bag()
    bag.put(Item("q"))
    bag.top().n = 9
    print(bag.top())
    numbers: Bag[int] = Bag()
    numbers.put(3)
    n = numbers.top()
    numbers.put(4)
    print(n, last([1, 2]), last(shelf.items))
    through(shelf).n = 77
    held = await later(shelf)
    print(held)


if __name__ == "__main__":
    asyncio.run(main())
