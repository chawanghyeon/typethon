from typing import Self

from typethon import inout


class Shape:
    def __init__(self, size: int) -> None:
        self.size: int = size

    def grow(self: inout[Self], by: int) -> int:
        self.size += by
        return self.size


class Square(Shape):
    def grow(self: inout[Self], by: int) -> int:
        self.size += by * by
        return self.size


def enlarge(shape: inout[Shape], by: int) -> int:
    return shape.grow(by) + shape.size


def main() -> None:
    print(enlarge(Square(1), 3), enlarge(Shape(1), 3))
    square = Square(2)
    enlarge(square, 2)
    print(square.size)


if __name__ == "__main__":
    main()
