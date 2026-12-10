from dataclasses import dataclass
from enum import Enum

from typethon import own


@dataclass
class Point:
    x: int
    y: int


class Color(Enum):
    RED = 1
    GREEN = 2


def kind(v: int | str | None) -> str:
    match v:
        case None:
            return "nothing"
        case 0:
            return "zero"
        case int(n) if n < 0:
            return f"negative {n}"
        case int(n):
            return f"int {n + 1}"
        case "":
            return "empty"
        case str(s):
            return f"str {s.upper()}"


def late_none(v: int | str | None) -> str:
    match v:
        case int(n):
            return f"int {n}"
        case None:
            return "none"
        case str(s):
            return s


def where(v: Point | tuple[int, int] | bool) -> str:
    match v:
        case Point(x=0, y=y):
            return f"on the y axis at {y}"
        case Point(x, y):
            return f"point {x} {y}"
        case (a, b):
            return f"pair {a + b}"
        case True:
            return "yes"
        case False:
            return "no"


def length(v: own[list[int] | str]) -> int:
    match v:
        case list(items):
            items.append(0)
            return len(items)
        case str():
            return len(v)


def area(p: tuple[int, int] | None) -> int:
    match p:
        case (a, b):
            return a * b
        case None:
            return -1


def paint(c: Color | str) -> str:
    match c:
        case Color.RED:
            return "red"
        case Color.GREEN:
            return "green"
        case str(name):
            return name


def main() -> None:
    values: list[int | str | None] = [None, 0, -3, 4, "", "hi"]
    for v in values:
        print(kind(v), late_none(v))
    print(where(Point(0, 5)), where(Point(1, 2)), where((3, 4)), where(True), where(False))
    print(length([1, 2]), length("abc"), area((2, 3)), area(None))
    print(paint(Color.RED), paint(Color.GREEN), paint("blue"))
    match values[3]:
        case int(n):
            print("fourth is", n)
        case _:
            print("fourth is not an int")


if __name__ == "__main__":
    main()
