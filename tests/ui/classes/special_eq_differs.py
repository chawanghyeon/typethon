from dataclasses import dataclass


@dataclass
class Shape:  # noqa: PLW1641
    size: int

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Shape):
            return NotImplemented
        return self.size == other.size


@dataclass
class Square(Shape):
    pass


def same(a: Shape, b: Shape) -> bool:
    return a == b


def among(a: Shape, xs: list[Shape]) -> bool:
    return a in xs


def main() -> None:
    print(same(Shape(1), Square(1)), among(Shape(1), [Square(1)]))


if __name__ == "__main__":
    main()
