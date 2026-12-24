from dataclasses import dataclass

FIRST: int = "one"
SECOND: int = FIRST + 1
THIRD: int = 3


@dataclass
class Shape:
    width: int


Shape: int = 4


@dataclass
class 도형:
    넓이: Missing


@dataclass
class Sized:
    size: int

    @property
    def size(self) -> int:
        return 1


@dataclass
class Named(Sized):
    name: str


def later() -> int:
    return SECOND + THIRD


def widened(shape: Shape) -> Shape:
    return Shape(shape.width + THIRD)


def counted(shapes: "list[도형]") -> int:
    return len(shapes)


def measured(named: Named) -> int:
    return named.size


def main() -> None:
    print(widened(Shape(1)).width)


if __name__ == "__main__":
    main()
