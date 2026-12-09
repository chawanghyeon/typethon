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
    if isinstance(s, Circle):
        s = Rect("r", 2.0)
        print(s.radius)


if __name__ == "__main__":
    main()
