from dataclasses import dataclass
from enum import Enum
from typing import NamedTuple


class Color(Enum):
    RED = "r"
    BLUE = "b"


class Span(NamedTuple):
    start: int
    stop: int
    label: str = "-"


class Pair(NamedTuple):
    left: Span
    weight: int


@dataclass
class Unit:
    color: Color | None
    marks: tuple[int, ...]
    best: int | None = None


def made(n: int) -> Span:
    print("made", n)
    return Span(n, n + 2, "b")


def main() -> None:
    spans = [Span(3, 5, "b"), Span(0, 2, "a")]
    print(spans[0] == (3, 5, "b"), (3, 5, "b") != spans[0], spans[1] <= (0, 2, "b"), spans[0] < (3, 5, "a"))
    print(made(3) == (3, 5, "b"), (0, 1, "") < made(0))
    plain = (3, 5, "b")
    print(plain == spans[0], spans[1] == plain)
    pair = Pair(spans[1], 4)
    print(pair == ((0, 2, "a"), 4), pair == (Span(0, 2, "a"), 5))
    unit = Unit(Color.RED, (1, 2, 3))
    print((unit.color, unit.marks) == (Color.RED, (1, 2, 3)), (unit.color, unit.marks) == (Color.BLUE, (1, 2, 3)))
    print((unit.color, unit.marks) == (Color.RED, (1, 2)), (7, 1) == (unit.best, 1))


if __name__ == "__main__":
    main()
