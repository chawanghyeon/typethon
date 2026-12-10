from dataclasses import dataclass

from typethon import own


@dataclass
class Shape:
    name: str

    def area(self) -> int:
        return 0


@dataclass
class Circle(Shape):
    r: int

    def area(self) -> int:
        return 3 * self.r * self.r


@dataclass
class Square(Shape):
    side: int

    def area(self) -> int:
        return self.side * self.side


def measure(v: Shape | int) -> int:
    match v:
        case Shape():
            return v.area()
        case int(n):
            return n


def keep(v: own[Shape | int | None]) -> Shape | int | None:
    return v


def main() -> None:
    c = Circle("c", 2)
    print(measure(c), measure(Square("s", 3)), measure(Shape("plain")), measure(7))
    print(c, keep(Square("t", 1)), keep(4), keep(None))
    shapes: list[Shape | int] = [Circle("a", 1), 5, Square("b", 2)]
    print([measure(s) for s in shapes], shapes[0])


if __name__ == "__main__":
    main()
