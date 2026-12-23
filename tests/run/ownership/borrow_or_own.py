from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Self

from typethon import inout, own


@dataclass
class Item:
    name: str
    n: int = 0
    tags: list[str] = field(default_factory=list)


@dataclass
class Shelf:
    items: dict[str, Item] = field(default_factory=dict)
    last: Item | None = None

    def counted(self: inout[Self], name: str) -> int:
        item = self.items.get(name)
        if item is None:
            item = Item(name)
            self.items[name] = item
            item = self.items[name]
        item.n += 1
        return item.n

    def remember(self: inout[Self], item: own[Item]) -> str:
        key = item.name
        self.items[key] = item
        item = self.items[key]
        item.tags.append("kept")
        return f"{item}"

    def latest(self: inout[Self], item: own[Item | None]) -> bool:
        self.last = item
        item = self.last
        if item is not None:
            item.n = 50
        return item is not None


def chosen(a: own[list[int]], b: own[list[int]], first: bool) -> list[int]:
    picked = a if first else b
    picked.append(0)
    return picked


def renewed(shelf: inout[Shelf]) -> list[str]:
    seen: list[str] = []
    item = Item("start", 1)
    for name in ("a", "b", "missing"):
        item.n += 10
        seen.append(f"{item.name}{item.n}")
        if name in shelf.items:
            item = shelf.items[name]
        else:
            item = Item(name, 5)
    seen.append(f"{item}")
    return seen


def handed(rows: inout[list[Item]]) -> None:
    item = rows[0]
    item.n += 1
    item = Item("made")
    alias = item
    alias.n = 7
    rows.append(alias)
    item = rows[0]
    print(item, len(rows))


def best(rows: list[Item]) -> int:
    top: Item | None = None
    for row in rows:
        if top is None or row.n > top.n:
            top = row
    if top is None:
        top = Item("none", -1)
    return top.n


def walked(rows: inout[list[list[int]]]) -> Iterator[int]:
    row = [0]
    for i in range(len(rows)):
        yield len(row)
        row = rows[i]
        row.append(i)
    yield sum(row)


async def waited(rows: inout[list[list[int]]]) -> int:
    row = [9]
    await asyncio.sleep(0)
    if rows:
        row = rows[0]
        row.append(4)
        await asyncio.sleep(0)
    else:
        row.append(8)
    return sum(row)


def swapped(n: int) -> list[int]:
    before, now = [0], [1]
    for i in range(n):
        after = [*before, *now, i]
        before = now
        now = after
    return now


async def main() -> None:
    shelf = Shelf()
    print(shelf.counted("a"), shelf.counted("a"), shelf.counted("b"))
    print(shelf.remember(Item("c")), shelf)
    print(shelf.latest(Item("d")), shelf.last)
    print(shelf.latest(None), shelf.last)
    print(chosen([1], [2], True), chosen([1], [2], False))
    print(renewed(shelf), shelf)
    rows = [Item("x"), Item("y", 3)]
    handed(rows)
    print(rows, best(rows), best([]))
    table = [[1], [2, 3]]
    print(list(walked(table)), table)
    print(await waited(table), await waited([]), table)
    print(swapped(3))


if __name__ == "__main__":
    asyncio.run(main())
