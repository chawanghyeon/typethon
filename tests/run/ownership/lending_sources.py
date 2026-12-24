from __future__ import annotations

from dataclasses import dataclass, field

from typethon import borrow


@dataclass
class Item:
    name: str
    tags: list[str] = field(default_factory=list)


@dataclass
class Box:
    held: Item | None = None
    pair: tuple[Item, int] = field(default_factory=lambda: (Item("p"), 1))


boxes = [Box(Item("one")), Box()]
table: dict[str, dict[int, Item]] = {"t": {1: Item("t1")}}
names = ["x", "y"]


def held(i: int) -> borrow[Item | None]:
    global boxes
    return boxes[i].held


def pair(i: int) -> borrow[tuple[Item, int]]:
    return boxes[i].pair


def cell(t: str, i: int) -> borrow[Item | None]:
    global table
    rows = table.get(t)
    if rows is None:
        return None
    return rows.get(i)


def row(t: str) -> borrow[dict[int, Item]]:
    global table
    return table[t]


def last_name() -> str:
    return names[-1]


def safe(t: str, i: int) -> borrow[Item | None]:
    try:
        return table[t][i]
    except KeyError:
        return None


def deep(n: int) -> borrow[Item | None]:
    return deep(n - 1) if n > 0 else cell("t", 1)


def echo(item: Item) -> borrow[Item]:
    return item


def tail(items: list[Item]) -> borrow[Item]:
    if len(items) == 1:
        return items[0]
    return items[-1]


def main() -> None:
    a = held(0)
    if a is not None:
        a.tags.append("z")
        a.name += "!"
    print(held(0), held(1), pair(0)[0].name, pair(1)[1])
    cell("t", 1)
    c = cell("t", 1)
    if c:
        c.name = "changed"
    print(cell("t", 1), cell("u", 1), cell("t", 2))
    row("t")[5] = Item("five")
    row("t").pop(1)
    print(row("t"), len(row("t")), 5 in row("t"))
    print(safe("t", 5), safe("t", 9), safe("q", 9), deep(3))
    print(last_name() + "!", [n.name for n in row("t").values()])
    x = Item("x")
    print(echo(boxes[0].pair[0]).name, echo(x).name)
    print(tail([Item("only")]).name, tail([Item("p"), Item("q")]))
    for k, v in row("t").items():
        print(k, v)
    found = held(0)
    while found is not None and len(found.tags) < 3:
        found.tags.append("w")
    print(held(0))
    del row("t")[5]
    print(table)


if __name__ == "__main__":
    main()
