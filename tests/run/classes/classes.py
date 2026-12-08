from __future__ import annotations

from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Item:
    name: str
    count: int


@dataclass
class Shelf:
    label: str
    items: list[Item]
    grid: list[list[int]]


def restock(shelf: inout[Shelf], name: own[str], count: int) -> None:
    for i in range(len(shelf.items)):
        if shelf.items[i].name == name:
            shelf.items[i].count += count
            return
    shelf.items.append(Item(name, count))


def total(shelf: Shelf) -> int:
    t = 0
    for item in shelf.items:
        t += item.count
    return t


def make_shelf(label: own[str]) -> Shelf:
    return Shelf(label, [], [[1, 2], [3]])


def main() -> None:
    shelf = make_shelf("A")
    restock(shelf, "apple", 3)
    restock(shelf, "pear", 2)
    restock(shelf, "apple", 4)
    print(shelf.label, len(shelf.items), total(shelf), shelf.items[0].count, shelf.items[-1].name)
    shelf.grid[1].append(4)
    shelf.grid.append([5])
    print(shelf.grid, shelf.grid[-1][0])
    last = shelf.items.pop()
    print(last.name, last.count, len(shelf.items))
    shelf.items[0] = Item("plum", 9)
    shelf.label = "B"
    print(shelf.label, shelf.items[0].name, total(shelf))
    print(make_shelf("C").grid[0][1], len(make_shelf("D").label))


if __name__ == "__main__":
    main()
