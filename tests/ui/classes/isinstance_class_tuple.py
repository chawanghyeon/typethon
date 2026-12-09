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
    s: Shape = Circle("c", 1.0)
    print(isinstance(s, (Circle, Rect)))


if __name__ == "__main__":
    main()
