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


def main() -> None:
    s: Shape = Circle("c", 1)
    t = (s, 2)
    match t:
        case (Circle(r=r), n):
            print(r, n)
        case _:
            print("other")


if __name__ == "__main__":
    main()
