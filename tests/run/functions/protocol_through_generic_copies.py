from typing import Generic, Protocol, TypeVar

T = TypeVar("T")


class Shape(Protocol):
    def area(self) -> int: ...


class Square:
    def __init__(self, side: int) -> None:
        self.side: int = side

    def area(self) -> int:
        return self.side * self.side


class Line:
    def __init__(self, size: int) -> None:
        self.size: int = size

    def area(self) -> int:
        return 0


class Box(Generic[T]):
    def __init__(self) -> None:
        self.items: list[T] = []

    def count(self) -> int:
        return len(self.items)


def twice(x: T, n: int) -> list[int]:
    return [n, n]


def look(shape: Shape) -> int:
    box = Box[Shape]()
    print(box.count())
    return sum(twice(shape, shape.area()))


def main() -> None:
    shapes: list[Shape] = [Square(2), Line(3)]
    for s in shapes:
        print(look(s), twice(s, 1))
    print(look(Square(3)))


if __name__ == "__main__":
    main()
