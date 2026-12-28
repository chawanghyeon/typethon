from dataclasses import dataclass
from enum import Enum, IntEnum, StrEnum
from typing import NamedTuple


class Color(StrEnum):
    RED = "red"
    BLUE = "blue"


class Paint(str, Enum):  # noqa: UP042
    RED = "red"
    WHITE = "white"


class Level(IntEnum):
    LOW = 1
    HIGH = 2


class Plain(Enum):
    RED = "red"


class Point(NamedTuple):
    x: int
    y: int


class Size(NamedTuple):
    width: int
    height: int


class Tag(NamedTuple):
    name: Color
    extra: int | None


class Label(NamedTuple):
    name: str
    extra: int


@dataclass
class Cell:
    paint: Color | str


def texts() -> None:
    paints: list[Color | str] = [Color.RED, "red", "green", Color.BLUE, "blue"]
    print(paints[0] == paints[1], paints[0] == paints[2], Cell(Color.BLUE) == Cell("blue"))
    counts: dict[Color | str, int] = {}
    for paint in paints:
        counts[paint] = counts.get(paint, 0) + 1
    print(len(counts), sorted(counts.values()))
    seen: set[Color | str] = {Color.RED}
    print("red" in seen, "blue" in seen)
    seen.add("red")
    print(len(seen))


def two_enums() -> None:
    kinds: list[Color | Paint | Plain] = [Color.RED, Paint.RED, Plain.RED, Color.BLUE, Paint.WHITE]
    print([kinds[0] == kind for kind in kinds])
    print(len(set(kinds)))


def numbers() -> None:
    rows: list[tuple[Level | int, str]] = [(Level.LOW, "a"), (1, "b"), (3, "c"), (2, "d"), (Level.HIGH, "e")]
    table: dict[Level | int, list[str]] = {}
    for level, name in rows:
        table.setdefault(level, []).append(name)
    print(len(table), list(table.values()))
    print(rows[0][0] == rows[1][0], rows[3][0] != rows[4][0])
    pairs: set[tuple[Level | int, int]] = {(Level.LOW, 0), (1, 0), (Level.HIGH, 0)}
    print(len(pairs))


def named() -> None:
    items: list[Point | Size] = [Point(1, 2), Size(1, 2), Size(2, 1), Point(2, 1)]
    print(items[0] == items[1], items[0] == items[2], items[2] != items[3])
    counts: dict[Point | Size, int] = {}
    for item in items:
        counts[item] = counts.get(item, 0) + 1
    print(counts)
    marks: list[Tag | Label] = [Tag(Color.RED, 1), Label("red", 1), Tag(Color.RED, None), Label("blue", 1)]
    print([marks[0] == mark for mark in marks], [marks[1] == mark for mark in marks])
    print(len(set(marks)))


def main() -> None:
    texts()
    two_enums()
    numbers()
    named()


if __name__ == "__main__":
    main()
