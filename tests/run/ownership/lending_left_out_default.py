from collections import OrderedDict
from dataclasses import dataclass
from typing import Self

from typethon import borrow, inout, own


@dataclass
class Point:
    x: int


class Shelf:
    def __init__(self) -> None:
        self.held: OrderedDict[str, Point] = OrderedDict()

    def put(self: inout[Self], key: str, value: own[Point]) -> None:
        self.held[key] = value

    def get(self, key: str) -> borrow[Point | None]:
        return self.held.get(key)


def pick(p: Point, other: Point | None = None) -> borrow[Point | None]:
    return p if p.x else other


def left_out(p: Point) -> borrow[Point | None]:
    return pick(p)


def written(p: Point) -> borrow[Point | None]:
    return pick(p, None)


def main() -> None:
    shelf = Shelf()
    shelf.put("a", Point(1))
    print(shelf.get("a"), shelf.get("b"))
    print(left_out(Point(0)), written(Point(1)))
    kept = None
    for n in range(3):
        kept = pick(Point(n), None) is None
    print(kept)


if __name__ == "__main__":
    main()
