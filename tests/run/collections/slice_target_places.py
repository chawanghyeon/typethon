from __future__ import annotations

from dataclasses import dataclass

from typethon import inout


@dataclass
class Bag:
    items: list[int]
    names: list[str]

    def trim(self: inout[Bag], n: int) -> None:
        del self.items[n:]
        self.names[:1] = ["first", "second"]


def grow(xs: inout[list[str]], more: list[str]) -> None:
    xs[1:1] = more
    xs[-1:] = [x + "!" for x in xs[-1:]]


def main() -> None:
    bag = Bag([1, 2, 3, 4], ["a"])
    bag.trim(2)
    bag.items[1:] = bag.items[:1] * 2
    bag.names[1:] = bag.names
    print(bag)
    names = ["x", "y"]
    grow(names, ["m", "n"])
    print(names)
    table: dict[str, list[int]] = {"a": [1, 2, 3]}
    table["a"][1:2] = [9, 9]
    del table["a"][:1]
    print(table)
    grid = [[1, 2, 3], [4, 5, 6]]
    grid[1][1:] = [0]
    del grid[0][::2]
    print(grid)
    xs = [1, 2, 3]
    try:
        xs[::0] = [1]
    except ValueError as e:
        print(e)
    try:
        del xs[::0]
    except ValueError as e:
        print(e)
    print(xs)
    ys = [10, 20, 30]
    i = 1
    ys[i : i + 1] = [i, i]
    ys[i:] = [len(ys)] * 3
    print(ys)


if __name__ == "__main__":
    main()
