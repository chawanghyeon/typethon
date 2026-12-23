from collections.abc import Sequence
from typing import TypeVar

from typethon import inout


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def area(self) -> float:
        return 0.0


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("square")
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side


class Circle(Shape):
    def __init__(self, r: float) -> None:
        super().__init__("circle")
        self.r: float = r

    def area(self) -> float:
        return 3.0 * self.r * self.r


S = TypeVar("S", bound=Shape)


def largest(shapes: Sequence[S]) -> str:
    best = shapes[0]
    for s in shapes:
        if s.area() > best.area():
            best = s
    return f"{best.name} {best.area()}"


def first(shapes: inout[list[S]]) -> S:
    return shapes.pop(0)


def describe(shape: Shape) -> str:
    return f"{shape.name}:{shape.area()}"


def label(s: S) -> str:
    return describe(s) + "/" + s.name


def main() -> None:
    squares = [Square(1.0), Square(3.0), Square(2.0)]
    circles = [Circle(1.0), Circle(0.5)]
    print(largest(squares), largest(circles), label(Square(2.0)), label(Circle(1.0)))
    print(first(squares).side, first(circles).r, len(squares))


if __name__ == "__main__":
    main()
