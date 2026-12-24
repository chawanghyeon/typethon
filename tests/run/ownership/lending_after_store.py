from __future__ import annotations

from dataclasses import dataclass, field
from typing import Self

from typethon import borrow, inout, own


@dataclass
class Item:
    name: str
    n: int
    tags: list[str] = field(default_factory=list)


@dataclass
class Store:
    rows: dict[str, Item] = field(default_factory=dict)
    order: list[Item] = field(default_factory=list)
    last: Item | None = None
    grid: dict[str, dict[int, Item]] = field(default_factory=dict)

    def add(self: inout[Self], item: own[Item]) -> borrow[Item]:
        key = item.name
        self.rows[key] = item
        item = self.rows[key]
        return item

    def push(self: inout[Self], item: own[Item]) -> borrow[Item]:
        self.order.append(item)
        item = self.order[-1]
        item.n += 1
        return item

    def place(self: inout[Self], item: own[Item]) -> str:
        key = item.name
        key2 = item.n
        self.grid[key][key2] = item
        item = self.grid[key][key2]
        item.tags.append("placed")
        return f"{item.name}{item.n}"


table: dict[int, Item] = {}


def register(n: int, name: str) -> borrow[Item]:
    global table
    made = Item(name, n)
    key = made.n
    table[key] = made
    made = table[key]
    made.tags.append("new")
    return made


def rename(n: int, name: str) -> borrow[Item | None]:
    global table
    if n not in table:
        return None
    changed = Item(name, n, ["renamed"])
    table[n] = changed
    changed = table[n]
    return changed


def main() -> None:
    store = Store()
    print(store.add(Item("a", 1)))
    print(len(store.rows))
    pushed = store.push(Item("b", 2))
    print(pushed.n)
    print(store.order)
    store.grid["c"] = {}
    print(store.place(Item("c", 3)), store.grid)
    print(register(7, "x").tags, table)
    print(rename(7, "y"))
    print(rename(8, "z"), table[7].tags)
    rows: list[Item] = []
    for i in range(3):
        item = Item(str(i), i)
        rows.append(item)
        item = rows[-1]
        item.n *= 10
        if item.n > 5:
            print("big", item.name)
    print(rows)
    latest = Item("last", 9)
    store.last = latest
    latest = store.last
    print(latest.name, store.last)


if __name__ == "__main__":
    main()
