from typing import NamedTuple, Self

from typethon import inout


class Point(NamedTuple):
    x: int
    y: int = 0


class Entry(NamedTuple):
    name: str
    size: int


class Holder:
    def __init__(self, at: Point) -> None:
        self.at: Point = at

    def shift(self: inout[Self]) -> int:
        self.at = self.at._replace(x=self.at.x + 1, y=self.at.y + 10)
        return self.at.x


def rebuilt(held: inout[Holder]) -> Point:
    return held.at._replace(x=held.shift())


def corner(n: int) -> Point:
    print("corner", n)
    return Point(n, n + 1)


def moved(point: Point, dx: int) -> Point:
    return point._replace(x=point.x + dx)


def main() -> None:
    p = Point(1, 2)
    print(p._replace(y=5), p, p._replace(), p._replace(y=3, x=4))
    print(p._asdict(), corner(3)._asdict(), Point._fields, p._fields)
    entry = Entry("a", 1)
    row: dict[str, int | str] = entry._asdict()
    print(row, entry._replace(name="b"), entry._replace(size=9))
    held = Holder(p)
    print(held.shift(), held.at, moved(held.at, 10))
    print(rebuilt(held), held.at)
    names = p._fields
    known = Entry._fields
    print(names, known[0], "size" in known)
    for name in Point._fields:
        print(name)
    for name, value in p._asdict().items():
        print(name, value)
    print([name for name in Entry._fields], len(Point._fields), ", ".join(Point._fields))


if __name__ == "__main__":
    main()
