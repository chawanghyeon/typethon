from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class Shape:
    n: int

    def area(self) -> int:
        return self.n


@dataclass
class Big(Shape):
    def area(self) -> int:
        return self.n * 100


def apply(f: Callable[[Shape], int], s: Shape) -> int:
    return Shape.area(s)


def main() -> None:
    print(apply(Shape.area, Big(3)), apply(Shape.area, Shape(3)))


if __name__ == "__main__":
    main()
