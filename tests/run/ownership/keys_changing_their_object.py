from dataclasses import dataclass
from typing import Self

from typethon import borrow, inout


@dataclass
class Row:
    n: int


class Shelf:
    def __init__(self) -> None:
        self.held: dict[int, int] = {}

    def __getitem__(self, key: int) -> int:
        print("get", key)
        return self.held.get(key, 0)

    def __setitem__(self: inout[Self], key: int, value: int) -> None:
        print("set", key, value)
        self.held[key] = value


class Index:
    def __init__(self) -> None:
        self.shelves: list[Shelf] = [Shelf(), Shelf()]

    def __getitem__(self, key: int) -> borrow[Shelf]:
        print("shelf", key)
        return self.shelves[key]


class Store:
    def __init__(self) -> None:
        self.step: int = 0
        self.free: int = 1
        self.xs: list[int] = [0, 0, 0, 0, 0]
        self.rows: list[Row] = [Row(0), Row(0), Row(0), Row(0)]
        self.grid: list[list[int]] = [[0, 0, 0], [0, 0, 0]]
        self.table: dict[int, dict[int, int]] = {0: {}, 1: {}}
        self.counts: dict[int, int] = {}
        self.names: dict[int, list[str]] = {}
        self.shelf: Shelf = Shelf()
        self.index: Index = Index()

    def tick(self: inout[Self]) -> int:
        self.step += 1
        print("tick", self.step)
        return self.step

    def weight(self) -> int:
        print("weight", self.step)
        return self.step + 1

    def on_lists(self: inout[Self]) -> None:
        self.xs[self.tick()] = self.step
        self.xs[self.tick()] += self.step
        self.rows[self.tick()].n += 1
        self.grid[0][self.weight() % 3] = self.step
        self.grid[1][self.weight() % 3] += self.weight()
        print(self.xs[self.tick()], self.xs, self.rows, self.grid)

    def on_dicts(self: inout[Self]) -> None:
        self.table[self.free][self.step] = self.step
        self.table[self.free][self.weight()] = self.step
        self.table[self.free][self.step] += self.weight()
        self.counts[self.tick()] = self.step
        self.counts[self.step] += self.weight()
        self.counts[self.tick() - 1] += self.weight()
        print(self.counts[self.tick() - 2])
        seen = self.tick()
        print(self.counts.get(seen, -1))
        self.names.setdefault(self.tick(), []).append("a")
        print(self.table, self.counts, self.names)
        del self.counts[self.tick() - 5]
        print(self.counts)

    def on_objects(self: inout[Self]) -> None:
        self.shelf[self.tick()] = self.step
        self.shelf[self.tick()] += self.weight()
        self.index[0][self.step] = self.weight()
        self.index[self.free][self.weight()] += self.weight()
        self.index[self.free][2] += self.step
        print(self.shelf[self.tick() - 1], self.shelf[self.weight()])
        print(self.shelf.held, self.index.shelves[0].held, self.index.shelves[1].held)


def grown(xs: inout[list[int]]) -> int:
    xs.append(0)
    return len(xs) - 1


def filled(d: inout[dict[int, int]]) -> int:
    d[len(d)] = 0
    return len(d) - 1


def on_names() -> None:
    xs = [1]
    xs[grown(xs)] = 5
    d: dict[int, int] = {}
    d[filled(d)] = 7
    print(d[filled(d)], xs)
    del d[filled(d)]
    print(d)


def main() -> None:
    store = Store()
    store.on_lists()
    store.on_dicts()
    store.on_objects()
    on_names()


if __name__ == "__main__":
    main()
