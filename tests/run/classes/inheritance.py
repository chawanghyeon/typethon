from dataclasses import dataclass
from typing import Self

from typethon import inout, own


class Shape:
    def __init__(self, name: str, tags: own[list[str]]) -> None:
        self.name: str = name
        self.tags: list[str] = tags

    def area(self) -> float:
        return 0.0

    def describe(self) -> str:
        return f"{self.name} of area {self.area()}"

    def tag(self: inout[Self], label: str) -> None:
        self.tags.append(label)

    @classmethod
    def unit(cls, name: str) -> Self:
        return cls(name, [])

    @property
    def title(self) -> str:
        return self.name.upper()


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("square", ["flat"])
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side

    def describe(self) -> str:
        return "a " + super().describe()

    @property
    def title(self) -> str:
        return super().title + "!"


class Blob(Shape):
    pass


class Cube(Square):
    def __init__(self, side: float, depth: int) -> None:
        super().__init__(side)
        self.depth: int = depth

    def area(self) -> float:
        return super().area() * 6


@dataclass
class Point:
    x: int
    y: int

    def norm(self) -> int:
        return abs(self.x) + abs(self.y)


@dataclass
class Point3(Point):
    z: int = 0

    def norm(self) -> int:
        return super().norm() + abs(self.z)


class Pixel(Point):
    def shade(self) -> str:
        return "dark" if self.norm() < 3 else "light"


def main() -> None:
    s = Square(2.0)
    s.tag("red")
    print(s.describe(), s.tags, s.title, s.side)
    b = Blob.unit("blob")
    b.tag("soft")
    print(b.describe(), b.tags, b.title)
    c = Cube(1.5, 3)
    print(c.describe(), c.depth, c.name, c.tags)
    p = Point3(1, -2, 3)
    print(p, p.norm(), p == Point3(1, -2, 3), p == Point3(1, -2))
    q = Pixel(1, 1)
    print(q, q.norm(), q.shade(), q == Pixel(1, 1))


if __name__ == "__main__":
    main()
