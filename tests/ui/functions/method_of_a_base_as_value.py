from collections.abc import Callable


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def area(self) -> int:
        return 0

    def label(self) -> str:
        return "shape " + self.name


class Square(Shape):
    def __init__(self, side: int) -> None:
        super().__init__("square")
        self.side: int = side

    def area(self) -> int:
        return self.side * self.side


def measured(f: Callable[[Shape], int], shapes: list[Shape]) -> list[int]:
    return [f(s) for s in shapes]


def main() -> None:
    shapes: list[Shape] = [Square(3), Shape("dot")]
    label: Callable[[Shape], str] = Shape.label
    print([label(s) for s in shapes])
    print(measured(Shape.area, shapes))


if __name__ == "__main__":
    main()
