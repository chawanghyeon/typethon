from dataclasses import dataclass, field
from typing import Self

from typethon import borrow, inout


@dataclass
class V:
    n: int

    def __add__(self, other: "V") -> "V":
        print("add", self.n, other.n)
        return V(self.n + other.n)

    def __sub__(self, other: "V") -> "V":
        return V(self.n - other.n)


@dataclass
class Holder:
    v: V
    items: list[V] = field(default_factory=list)


class Grid:
    def __init__(self) -> None:
        self.cells: dict[int, int] = {}
        self.held: Holder = Holder(V(100), [V(5)])

    def __getitem__(self, key: int) -> int:
        print("get", key)
        return self.cells.get(key, 0)

    def __setitem__(self: inout[Self], key: int, value: int) -> None:
        print("set", key, value)
        self.cells[key] = value

    @property
    def top(self) -> borrow[Holder]:
        print("top")
        return self.held


class Shelf:
    def __init__(self) -> None:
        self.holders: list[Holder] = [Holder(V(1)), Holder(V(2))]

    def __getitem__(self, at: int) -> borrow[Holder]:
        print("shelf", at)
        return self.holders[at]


def index(i: int) -> int:
    print("index", i)
    return i


def key(k: str) -> str:
    print("key", k)
    return k


def value(n: int) -> int:
    print("value", n)
    return n


def made(n: int) -> V:
    print("made", n)
    return V(n)


def fields_of_items() -> None:
    xs = [Holder(V(1)), Holder(V(2))]
    xs[index(0)].v += made(10)
    xs[index(1)].v -= made(1)
    print(xs)
    rows = [[Holder(V(3))], [Holder(V(4))]]
    rows[index(1)][index(0)].v += V(5)
    print(rows)
    table = {"a": Holder(V(6))}
    table[key("a")].v += made(7)
    print(table)


def items() -> None:
    xs = [V(1), V(2), V(3)]
    xs[index(-1)] += made(4)
    xs[0] += xs[1]
    i = 1
    xs[i] += V(9)
    print(xs)
    rows = [[V(1), V(2)], [V(3), V(4)]]
    rows[index(1)][index(0)] += rows[index(0)][index(1)]
    print(rows)
    table = {"a": V(1), "b": V(2)}
    table[key("a")] += made(3)
    table["b"] += table["a"]
    word = "b"
    table[word] -= V(1)
    print(table)
    nested = {"x": [V(1)]}
    nested[key("x")][index(0)] += made(2)
    print(nested)
    deep = {"x": {"y": V(1)}}
    deep[key("x")][key("y")] += made(3)
    print(deep)
    holder = Holder(V(0), [V(1)])
    holder.items[index(0)] += made(5)
    print(holder)


def objects_with_items() -> None:
    grid = Grid()
    grid[index(2)] += value(3)
    grid[index(2)] *= value(4)
    grid[1 + 1] -= 1
    grids = [Grid(), Grid()]
    grids[index(1)][index(7)] += value(8)
    grids[index(0)][index(7)] = value(9)
    print(grid.cells, grids[0].cells, grids[1].cells)


def lent_by_methods() -> None:
    grid = Grid()
    grid.top.v += made(1)
    grid.top.items[index(0)] += made(2)
    grid.top.v.n += value(3)
    print(grid.held)
    shelf = Shelf()
    shelf[index(1)].v += made(4)
    shelf[index(0)].v.n += value(5)
    print(shelf.holders)


def entered() -> None:
    table: dict[str, Holder] = {}
    table.setdefault(key("a"), Holder(made(1))).v += made(2)
    table.setdefault(key("a"), Holder(made(3))).v += made(4)
    print(table)


def main() -> None:
    fields_of_items()
    items()
    objects_with_items()
    lent_by_methods()
    entered()


if __name__ == "__main__":
    main()
