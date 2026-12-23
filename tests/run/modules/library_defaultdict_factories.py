from collections import defaultdict
from dataclasses import dataclass
from typing import Self

from typethon import inout


class Pile:
    def __init__(self) -> None:
        self.n: int = 0

    def add(self: inout[Self], k: int) -> None:
        self.n += k


@dataclass
class Tag:
    n: int = 0
    name: str = ""


def new_list() -> list[str]:
    return ["start"]


def classes() -> None:
    piles: defaultdict[str, Pile] = defaultdict(Pile)
    piles["a"].add(2)
    piles["a"].add(3)
    piles["b"].add(1)
    for key in sorted(piles):
        print(key, piles[key].n)
    print(len(piles), "c" in piles)


def functions() -> None:
    d: defaultdict[int, list[str]] = defaultdict(new_list)
    d[1].append("x")
    gone = d[2]
    print(gone)
    print(dict(d.items()))
    print(len(d), d[1])
    print(d[3])


def lambdas() -> None:
    fives: defaultdict[str, int] = defaultdict(lambda: 5)
    fives["a"] += 1
    print(fives["a"], fives["b"], len(fives))
    lists: defaultdict[str, list[int]] = defaultdict(lambda: [0])
    lists["a"].append(1)
    print(lists["a"])
    print(lists["b"])
    names: defaultdict[int, str] = defaultdict(lambda: "none")
    print(names[1], len(names))


def nested() -> None:
    counts: defaultdict[str, defaultdict[str, int]] = defaultdict(lambda: defaultdict(int))
    counts["a"]["x"] += 1
    counts["a"]["x"] += 1
    counts["a"]["y"] += 1
    counts["b"]["x"] += 1
    for outer in sorted(counts):
        for inner in sorted(counts[outer]):
            print(outer, inner, counts[outer][inner])
    print(counts["a"])
    grid: defaultdict[int, defaultdict[int, set[int]]] = defaultdict(lambda: defaultdict(set))
    grid[1][2].add(3)
    grid[1][2].add(4)
    print(grid[1][2])
    print(len(grid))
    print(len(grid[1]))


def printing() -> None:
    tags: defaultdict[int, Tag] = defaultdict(Tag)
    tags[1].n += 2
    print(tags)
    print(len(tags[3].name), tags)


def main() -> None:
    classes()
    functions()
    lambdas()
    nested()
    printing()


if __name__ == "__main__":
    main()
