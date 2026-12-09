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
    c = Circle("c", 1.0)
    print(isinstance(c, Rect))


if __name__ == "__main__":
    main()
