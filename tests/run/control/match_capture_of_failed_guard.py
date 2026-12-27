from dataclasses import dataclass
from typing import NamedTuple


@dataclass
class Point:
    x: int
    y: int


class Pair(NamedTuple):
    left: int
    right: int


def last_seen(xs: list[int]) -> int:
    n = 0
    for x in xs:
        match x:
            case n if n > 5:
                print("big", n)
            case _:
                print("small", x)
    return n


def parts(pair: tuple[int, int]) -> tuple[int, int]:
    a, b = -1, -1
    match pair:
        case (a, b) if a == b:
            print("same")
        case _:
            print("apart")
    return a, b


def field(p: Point) -> int:
    x = 100
    match p:
        case Point(x, 0) if x > 3:
            print("far")
        case Point(y=y) if y > 50:
            print("high", y)
        case _:
            pass
    x += 1
    return x


def seen_by_next(n: int) -> str:
    k = 0
    match n:
        case k if k > 10:
            return f"large {k}"
        case 3:
            return f"three {k}"
        case k if k < 0:
            return f"negative {k}"
        case _:
            pass
    return f"other {k}"


def apart(v: int | str, xs: list[int]) -> str:
    total = sum(n for n in xs)
    match v:
        case int(n) if n < 0:
            return f"negative {n}"
        case int(n):
            return f"int {n + total}"
        case str(n):
            return n.upper()


def subject_again(given: Pair | int) -> str:
    x: Pair | int = given
    match x:
        case Pair(x, y) if x > y:
            return f"falling {x} {y}"
        case Pair(left=low):
            return f"rising {low} {x}"
        case int():
            return f"int {x}"


def main() -> None:
    print(last_seen([7, 3]))
    print(parts((1, 2)), parts((4, 4)))
    print(field(Point(1, 0)), field(Point(5, 0)), field(Point(7, 60)))
    print(seen_by_next(11), seen_by_next(3), seen_by_next(-1), seen_by_next(5))
    print(apart(-1, [1]), apart(2, [1, 3]), apart("a", [4, 6]))
    print(subject_again(Pair(3, 1)), subject_again(Pair(1, 3)), subject_again(4))


if __name__ == "__main__":
    main()
