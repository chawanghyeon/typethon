from typing import TypeVar

from typethon import borrow

T = TypeVar("T")


class Shape:
    def __init__(self, sides: int) -> None:
        self.sides: int = sides

    def first(self, items: list[T]) -> borrow[T]:
        return items[0]

    @staticmethod
    def pick(a: T, b: T, left: bool) -> borrow[T]:
        return a if left else b


    def nest(self, x: T, n: int) -> int:
        if n == 0:
            return 0
        return self.nest([x], n - 1)


class Square(Shape):
    def __init__(self) -> None:
        self.sides: int = 4


def corners(s: Shape) -> int:
    return s.first([s.sides])


def mixed() -> int:
    return Shape.pick(1, "a", True)


def main() -> None:
    print(corners(Square()), corners(Shape(3)), mixed())
    print(Shape(5).first(7), Shape(6).nest(1, 2))


if __name__ == "__main__":
    main()
