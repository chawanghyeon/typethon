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
    circles: list[Circle] = []
    if isinstance(s, Circle):
        circles.append(s)
    print(circles)


if __name__ == "__main__":
    main()
