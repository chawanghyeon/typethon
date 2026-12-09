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


@dataclass
class Point:
    x: int


def main() -> None:
    p = Point(1)
    match p:
        case Circle():
            print("circle")
        case _:
            print("other")


if __name__ == "__main__":
    main()
