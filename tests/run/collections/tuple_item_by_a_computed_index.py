from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple, Self

from typethon import inout

MOVES = ((0, 1), (1, 0), (0, -1), (-1, 0))
NAMES = ("low", "mid", "high")
LIMITS = (0.5, 0.9)


@dataclass
class Node:
    point: tuple[float, float]
    label: tuple[str, str]
    axis: int = 0
    left: Node | None = None


@dataclass
class Tree:
    root: Node
    seen: list[str]

    def step(self: inout[Self], at: int) -> str:
        here = self.root.point[self.root.axis]
        self.seen.append(self.root.label[at])
        return f"{here:.1f} {self.root.label[at - 2]!r}"


class Spot(NamedTuple):
    x: int
    y: int


def pick(n: int) -> int:
    print("index", n)
    return n


def base() -> tuple[str, str]:
    print("base")
    return ("x", "y")


def main() -> None:
    t = Tree(Node((1.0, 2.0), ("a", "b"), 1), [])
    print(t.step(1), t.step(0), t.seen)
    for d in range(4):
        r, c = MOVES[d]
        print(r, c, MOVES[d][c % 2], MOVES[(d + 1) % 4])
    counts = [0, 0, 0]
    order = (2, 0, 2)
    for i in range(3):
        counts[order[i]] += i + 1
    print(counts, base()[pick(1)])
    rows = [((3, 1), "c"), ((1, 2), "a"), ((2, 0), "b")]
    for axis in range(2):
        print(sorted(rows, key=lambda row: (row[0][axis], row[1])))
        rows.sort(key=lambda row: row[0][axis])
    level = sum(0.7 > limit for limit in LIMITS)
    print(NAMES[level], [NAMES[k] for k in (0, -1)], {NAMES[k]: k for k in range(3)})
    low, high = (0, 0), (5, 5)
    p = (3, 9)
    print(all(low[k] <= p[k] <= high[k] for k in range(2)))
    spot = Spot(4, 8)
    print([spot[k] for k in range(2)])
    may: tuple[int | None, int | None] = (None, 4)
    for k in range(2):
        got = may[k]
        print("none" if got is None else got + 1)
    try:
        print(NAMES[pick(3)])
    except IndexError as e:
        print(e)
    try:
        print(NAMES[pick(-4)])
    except IndexError as e:
        print(e)


if __name__ == "__main__":
    main()
