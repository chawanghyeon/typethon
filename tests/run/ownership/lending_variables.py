from __future__ import annotations

from dataclasses import dataclass, field

from typethon import borrow


@dataclass
class Item:
    name: str
    n: int
    tags: list[str] = field(default_factory=list)


@dataclass
class Box:
    last: Item | None = None
    items: list[Item] = field(default_factory=list)


table = {"a": Item("a", 1), "b": Item("b", 2)}


def find(key: str) -> borrow[Item]:
    global table
    return table[key]


def highest(rows: list[Item]) -> borrow[Item | None]:
    best: Item | None = None
    for row in rows:
        if best is None or row.n > best.n:
            best = row
    return best


def sharing() -> None:
    rows = [Item("x", 1), Item("y", 9), Item("z", 5)]
    shared = rows
    shared.append(Item("w", 4))
    print(len(shared))
    print(len(rows), rows[3])
    first = rows[0]
    second = first
    second.name = "both"
    print(first.name)
    print(rows[0].name)
    names = {"k": [1]}
    match names:
        case captured:
            captured["j"] = [2]
    print(names)


def main() -> None:
    global table
    rows = [Item("x", 1), Item("y", 9), Item("z", 5)]
    best = highest(rows)
    if best is not None:
        print(best.name)
    print(highest(rows), highest([]))
    front = rows[0] if rows else None
    print(front)
    none: list[Item] = []
    gone = none[0] if none else None
    print(gone)
    if front is not None:
        front.tags.append("t")
    print(rows[0])
    held: Item = rows[1]
    held.name += "!"
    print(rows[1])
    box = Box(None, [Item("b", 1)])
    pick = box.last if box.last is not None else box.items[0]
    print(pick)
    either = box.last if len(rows) > 9 else None
    print(either)
    found: Item | None = table.get("a")
    if found is not None:
        found.n += 10
    print(table["a"], find("a").n)
    named: Item = find("b")
    named.tags.append("n")
    print(table)
    grid = [[1, 2], [3]]
    line: list[int] = grid[0]
    line.append(7)
    print(grid)
    made: Item | None = None
    if len(rows) > 1:
        made = Item("own", 1)
    print(made)
    current: Item | None = rows[0]
    count = 0
    while current is not None:
        count += current.n
        current = rows[count] if count < 3 and count > 0 else None
    print(count)
    sharing()


if __name__ == "__main__":
    main()
