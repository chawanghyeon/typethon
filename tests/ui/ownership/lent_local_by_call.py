from dataclasses import dataclass

from typethon import borrow


@dataclass
class Point:
    x: int


def same(p: Point) -> borrow[Point]:
    return p


def through(n: int) -> borrow[Point]:
    made = Point(n)
    return same(made)


def direct(p: Point) -> borrow[Point]:
    return same(Point(p.x))


def main() -> None:
    print(through(1), direct(Point(2)))


if __name__ == "__main__":
    main()
