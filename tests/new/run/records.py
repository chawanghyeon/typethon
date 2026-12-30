import dataclasses
from dataclasses import astuple, dataclass, is_dataclass, replace
from enum import StrEnum
from typing import NamedTuple


class Color(StrEnum):
    RED = "red"
    BLUE = "blue"


class Point(NamedTuple):
    x: int
    y: int = 0

    def total(self) -> int:
        return self.x + self.y


class Size(NamedTuple):
    width: int
    height: int


class Row(NamedTuple):
    name: str
    marks: list[int]


@dataclass(frozen=True)
class Spot:
    at: Point
    label: str = "here"


def made(n: int) -> Point:
    print("made", n)
    return Point(n, n + 1)


def as_tuples() -> None:
    p = Point(3)
    x, y = p
    print(p, p[0], p[-1], p[1:], p[::-1], x, y, len(p), 3 in p, list(p), p.total())
    print(p == (3, 0), p < (3, 1), p + (5,), p == Size(3, 0), sorted([Point(2, 1), Point(1, 9), p]))
    print({p: "a"}[Point(3, 0)], len({p, Point(3), Point(4)}))
    print(p._replace(y=7), made(4)._replace(x=1), p._asdict(), Point._fields, p._fields)
    row = Row("a", [1, 2])
    row.marks.append(3)
    print(row, len(made(1)))
    either: list[Point | Size] = [p, Size(3, 0), Size(0, 3)]
    print([either[0] == one for one in either], len(set(either)))


def as_objects() -> None:
    s = Spot(Point(1, 2))
    print(replace(s, label="there"), dataclasses.replace(s, at=made(2)), s, astuple(s))
    print(is_dataclass(s), is_dataclass(s.at))


def texts() -> None:
    names: list[Color | str] = [Color.RED, "red", "blue", Color.BLUE, "green"]
    print([names[0] == one for one in names], len(set(names)), "blue" in set(names))


def caught(given: Point | int) -> str:
    x: Point | int = given
    match x:
        case Point(x, y) if x > y:
            return f"falling {x} {y}"
        case Point(x=low):
            return f"rising {low} {x}"
        case int():
            return f"int {x}"


def main() -> None:
    as_tuples()
    as_objects()
    texts()
    print(caught(Point(2, 1)), caught(Point(1, 2)), caught(5))


if __name__ == "__main__":
    main()
