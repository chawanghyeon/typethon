from dataclasses import dataclass


@dataclass
class Shape:
    name: str


@dataclass
class Circle(Shape):
    r: int


@dataclass
class Rect(Shape):
    w: int
    h: int


def kind(s: Shape) -> str:
    match s:
        case Circle():
            return "circle"
        case Rect():
            return "rect"


def main() -> None:
    print(kind(Circle("c", 1)))


if __name__ == "__main__":
    main()
