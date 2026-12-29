from enum import Enum, IntEnum, StrEnum
from typing import NamedTuple


class Extra(StrEnum):
    SIGNED = "signed"
    EXPRESS = "express"


class Level(IntEnum):
    HIGH = 3
    LOW = 1


class Mark(Enum):
    X = "x"
    CIRCLE = "o"


class Route(NamedTuple):
    prefix: str
    action: Extra
    metric: int = 0

    def __str__(self) -> str:
        return self.prefix


def texts() -> None:
    print(sorted([Extra.SIGNED, Extra.EXPRESS]))


def numbers() -> None:
    print(sorted({Level.HIGH, Level.LOW}), max([Level.LOW, Level.HIGH]), min(Extra.SIGNED, Extra.EXPRESS))


def counted() -> None:
    for i, m in enumerate(Mark, start=1):
        print(i, m)


def beside() -> None:
    for m, name in zip(Mark, ["a", "b"], strict=True):
        print(m, name)


def records() -> None:
    routes = [Route("b", Extra.SIGNED), Route("a", Extra.EXPRESS)]
    print(sorted(routes), max(routes))


def pairs_sorted() -> None:
    pairs = [(Level.HIGH, "a"), (Level.LOW, "b")]
    pairs.sort()
    print(pairs, sorted(pairs, key=lambda p: p[0]))


def extremes(levels: list[Level], names: set[Extra]) -> None:
    print(max(levels, default=Level.LOW), min(n for n in names), max(Extra.SIGNED, Extra.EXPRESS))
    print(min((n.value, level) for n in names for level in levels), (Level.LOW, "z") < (Level.HIGH, "a"))
    print([Level.LOW] < [Level.HIGH], sorted(levels, reverse=True))
    print([str(m) for m, _ in zip(Mark, range(2), strict=True)])


def main() -> None:
    texts()
    numbers()
    counted()
    beside()
    records()
    pairs_sorted()
    extremes([Level.HIGH, Level.LOW, Level.HIGH], {Extra.SIGNED, Extra.EXPRESS})


if __name__ == "__main__":
    main()
