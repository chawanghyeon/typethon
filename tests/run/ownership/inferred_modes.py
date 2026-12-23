from __future__ import annotations

from dataclasses import dataclass
from typing import Self

from typethon import inout, own


@dataclass
class Counter:
    n: int
    seen: list[str]

    def bump(self: inout[Self]) -> int:
        self.n += 1
        return self.n

    def note(self: inout[Self], name: str) -> None:
        self.seen.append(name)
        self.bump()


class Bag:
    def __init__(self, items: own[list[int]]) -> None:
        self.items: list[int] = items

    def add(self: inout[Self], item: int) -> None:
        self.items.append(item)


def poke(c: inout[Counter]) -> None:
    c.bump()
    c.note("poked")


def grow(rows: inout[list[list[int]]]) -> None:
    row = rows[0]
    row.append(3)


def grow_in(d: inout[dict[str, list[int]]]) -> None:
    x = d.get("a")
    if x is not None:
        x.append(3)


def clear(xs: inout[list[int]]) -> None:
    del xs[1:]
    xs[:1] = [0]


def keep(v: own[list[int] | None]) -> list[int]:
    if v is not None:
        return v
    return []


def made(n: int) -> Bag:
    items = list(range(n))
    return Bag(items)


def shout(text: str) -> str:
    text = text.strip()
    text += "!"
    return text.upper()


def show(s: str, n: int) -> None:
    print(s, n)


def extend(names: inout[list[str]]) -> int:
    names.append("z")
    return len(names)


class Shape:
    def grow(self: inout[Self]) -> int:
        return 0


class Square(Shape):
    def __init__(self, side: int) -> None:
        self.side: int = side

    def grow(self: inout[Self]) -> int:
        self.side += 1
        return self.side


def main() -> None:
    c = Counter(0, [])
    poke(c)
    c.note("again")
    print(c.n, c.seen)
    rows = [[1], [2]]
    grow(rows)
    grow([[1]])
    print(rows)
    d = {"a": [1, 2]}
    grow_in(d)
    grow_in({"a": [0]})
    print(d)
    xs = [1, 2, 3]
    clear(xs)
    print(xs, keep([1]), keep(None))
    bag = made(3)
    bag.add(9)
    print(bag.items, len(Bag([1, 2]).items))
    word = "  hey "
    print(shout(word), [word])
    names = ["a"]
    first = names[0]
    show(first, extend(names))
    names.append("c")
    print(first, names)
    square = Square(2)
    print(square.grow(), square.side)


if __name__ == "__main__":
    main()
