from dataclasses import dataclass


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    radius: float


@dataclass
class Rect(Shape):
    w: float


def main() -> None:
    s: Shape | None = Circle("c", 1.0)
    print(isinstance(s, Circle))


if __name__ == "__main__":
    main()
