from typing import TypeVar

from typethon import own


class Shape:
    def __init__(self, side: int) -> None:
        self.side: int = side

    @property
    def area(self) -> int:
        return self.side * self.side


class Cube(Shape):
    @property
    def area(self) -> int:
        return 6 * self.side * self.side


S = TypeVar("S", bound=Shape)
T = TypeVar("T")


def total_area(shapes: list[S]) -> int:
    return sum(s.area for s in shapes)


def area_with(s: S, extra: own[T]) -> tuple[int, T]:
    return s.area, extra


def main() -> None:
    print(total_area([Shape(1), Shape(2)]), total_area([Cube(1)]))
    print(area_with(Cube(2), "cm"))


if __name__ == "__main__":
    main()
