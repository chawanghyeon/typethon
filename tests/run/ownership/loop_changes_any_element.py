from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Shape:
    size: int

    def grow(self: inout[Self], k: int) -> None:
        self.size += k


@dataclass
class Square(Shape):
    pass


def main() -> None:
    shapes: list[Shape] = [Shape(1), Square(2)]
    for s in shapes:
        s.grow(10)
    for s in reversed(shapes):
        s.size *= 2
    groups = [{1, 2}, {3}]
    for g in groups:
        g.add(9)
    pairs = [([1], "a"), ([2, 3], "b")]
    for p in pairs:
        p[0].append(0)
    print(shapes, groups, pairs)


if __name__ == "__main__":
    main()
