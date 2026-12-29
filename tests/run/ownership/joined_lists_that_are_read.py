from __future__ import annotations

from typing import Self

from typethon import inout, own


class Item:
    def __init__(self, name: str, tags: own[list[str]]) -> None:
        self.name: str = name
        self.tags: list[str] = tags


class Shelf:
    def __init__(self) -> None:
        self.front: list[Item] = [Item("front", ["x"])]
        self.back: list[Item] = []

    def names(self) -> list[str]:
        return [item.name for item in self.front + self.back]

    def fill(self: inout[Self], name: str) -> None:
        self.back.append(Item(name, [name] * 2))


def first(items: list[Item], more: list[Item]) -> str:
    for item in items + more:
        if item.tags:
            return item.name
    return "none"


def widths(rows: list[list[str]], header: list[str]) -> list[int]:
    return [max(len(row[i]) for row in rows + [header]) for i in range(len(header))]  # noqa: RUF005


def failing(items: list[Item]) -> int:
    seen = 0
    try:
        for item in items + items:
            seen += 1
            if item.tags[1]:
                seen += 10
    except IndexError as e:
        print(e)
    return seen


def main() -> None:
    header = ["name", "size"]
    rows = [["a", "b"], ["ccc", "dddddd"]]
    print(widths(rows, header), widths([], header))
    for row in [header] + rows + [header]:  # noqa: RUF005
        print("|".join(row))
    items = [Item("x", [])]
    more = [Item("z", ["t"]), Item("y", ["u", "v"])]
    last = Item("last", [])
    print(first(items, more), first([], items), failing(more))
    for n, item in enumerate(items + more + items):
        print(n, item.name, end=" ")
    print()
    for item in [*items, last, *more]:
        print(item.name, end=" ")
    print()
    print(len(items + more), any(i.name == "z" for i in items + more), sum(len(i.tags) for i in more + more))
    for item in sorted(more + items, key=lambda i: i.name):
        print(item.name, item.tags)
    shelf = Shelf()
    shelf.fill("back")
    print(shelf.names(), header, last.name)
    table = {"a": [[1, 2]], "b": [[3]]}
    print(table["a"] + table["b"], [sum(xs) for xs in table["a"] + table["b"]])
    items.append(last)
    print([i.name for i in items])


if __name__ == "__main__":
    main()
