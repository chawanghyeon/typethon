from dataclasses import dataclass
from enum import Enum, IntEnum


class Color(Enum):
    RED = 1
    BLUE = 2


class Level(IntEnum):
    LOW = 1
    HIGH = 10


@dataclass
class Point:
    x: int
    y: int


@dataclass
class Money:
    cents: int

    def __format__(self, spec: str) -> str:
        return f"<{spec}:{self.cents}>"

    def __str__(self) -> str:
        return f"{self.cents}c"


def show_point(template: str, p: Point) -> None:
    try:
        print(template.format(p))
    except TypeError as e:
        print(e)


def show_list(template: str, xs: list[int]) -> None:
    try:
        print(template.format(xs))
    except TypeError as e:
        print(e)


def show_optional(template: str, x: int | None) -> None:
    try:
        print(template.format(x), end=" ")
        print("%s%%" % x)  # noqa: UP031
    except TypeError as e:
        print(e)


def number(template: str, p: Point) -> None:
    try:
        print(template % p)
    except TypeError as e:
        print(e)


def main() -> None:
    p = Point(1, 2)
    for template in ["{}", "{!r}", "{0!s:>16}|", "{:>16}"]:
        show_point(template, p)
        show_list(template, [1, 2])
        show_optional(template, None)
        show_optional(template, 5)
    print(p.x)
    money = "{} {:abc} {!s:>6} {!r}"
    m = Money(250)
    print(money.format(m, m, m, m))
    colors = "{} {:>12} {!r}"
    print(colors.format(Color.RED, Color.BLUE, Color.RED))
    levels = "{} {:03d} {!r}"
    print(levels.format(Level.LOW, Level.HIGH, Level.HIGH))
    old = "%s %d %r"
    print(old % (Color.RED, Level.HIGH, p))
    for template in ["%s", "%d", "%x", "%f"]:
        number(template, p)
    try:
        raise ValueError("bad")
    except ValueError as err:
        line = "{} {!r}"
        print(line.format(err, err))
        print(" ".join(["%s", "%r"]) % (err, err))


if __name__ == "__main__":
    main()
