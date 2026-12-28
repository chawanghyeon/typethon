from enum import StrEnum
from pathlib import Path
from typing import NamedTuple


class Color(StrEnum):
    RED = "red"
    BLUE = "blue"


class Whole(NamedTuple):
    items: list[list[int]]


class Part(NamedTuple):
    items: list[list[float]]


class Named(NamedTuple):
    counts: dict[str, int]
    seen: set[str]


class Painted(NamedTuple):
    counts: dict[Color, float]
    seen: set[Color]


class Texts(NamedTuple):
    parts: tuple[str, ...]


class Colors(NamedTuple):
    parts: tuple[Color, ...]


class Pair(NamedTuple):
    parts: tuple[Color, str]


class Source(NamedTuple):
    pair: tuple[Path, str]


class Target(NamedTuple):
    pair: tuple[str, Path]


class Again(NamedTuple):
    pair: tuple[Path, Color]


def lists() -> None:
    rows: list[Whole | Part] = [Whole([[1, 2], []]), Part([[1.0, 2.0], []]), Part([[1.0, 2.5], []]), Part([[1.0]])]
    print([rows[0] == row for row in rows], [rows[1] == row for row in rows])
    empty: list[Whole | Part] = [Whole([]), Part([])]
    print(empty[0] == empty[1], empty[0] != empty[1])


def tables() -> None:
    held: list[Named | Painted] = [
        Named({"red": 1}, {"blue"}),
        Painted({Color.RED: 1.0}, {Color.BLUE}),
        Painted({Color.RED: 1.5}, {Color.BLUE}),
        Painted({Color.BLUE: 1.0}, {Color.BLUE}),
        Painted({Color.RED: 1.0}, {Color.RED}),
    ]
    print([held[0] == table for table in held], [held[1] == table for table in held])


def keys() -> None:
    found: dict[Texts | Colors | Pair, int] = {}
    found[Texts(("red", "blue"))] = 1
    found[Colors((Color.RED, Color.BLUE))] = 2
    found[Pair((Color.RED, "blue"))] = 3
    found[Colors((Color.RED,))] = 4
    print(len(found), list(found.values()))


def paths() -> None:
    moves: list[Source | Target | Again] = [
        Source((Path("a"), "red")),
        Target(("a", Path("red"))),
        Again((Path("a"), Color.RED)),
        Again((Path("a"), Color.BLUE)),
    ]
    print([moves[0] == move for move in moves], [moves[1] == move for move in moves])
    counts: dict[Source | Target | Again, int] = {}
    for move in moves:
        counts[move] = counts.get(move, 0) + 1
    print(len(counts), list(counts.values()))


def main() -> None:
    lists()
    tables()
    keys()
    paths()


if __name__ == "__main__":
    main()
