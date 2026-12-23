from typing import Self

from typethon import inout


class Point:
    __slots__ = ("x", "y")

    def __init__(self, x: int, y: int) -> None:
        self.x: int = x
        self.y: int = y

    def norm1(self) -> int:
        return abs(self.x) + abs(self.y)

    def moved(self, dx: int) -> "Point":
        return Point(self.x + dx, self.y)


class Named:
    __slots__ = ["name"]

    def __init__(self, name: str) -> None:
        self.name: str = name

    def rename(self: inout[Self], name: str) -> None:
        self.name = name


class Nothing:
    __slots__ = ()

    def hello(self) -> str:
        return "hello"


def main() -> None:
    p = Point(3, -4)
    print(p.norm1(), p.moved(2).x, p.y)
    n = Named("a")
    n.rename("b")
    print(n.name, Nothing().hello())


if __name__ == "__main__":
    main()
