from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Point:
    x: int
    y: int

    def moved(self, by: int) -> "Point":
        return Point(self.x + by, self.y)


class Shape:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def area(self) -> float:
        return 0.0

    def show(self) -> None:
        print(self.name, self.area())


class Square(Shape):
    def __init__(self, side: float) -> None:
        super().__init__("square")
        self.side: float = side

    def area(self) -> float:
        return self.side * self.side


class ParseError(ValueError):
    pass


def grow(p: inout[Point]) -> None:
    p.x += 10


def parse(n: int) -> int:
    if n > 2:
        raise ParseError("too big")
    return n


def find(n: int) -> Point | None:
    if n == 0:
        return None
    return Point(n, n)


def main() -> None:
    p = Point(1, 2)
    grow(p)
    q = p.moved(5)
    print(p, q, p == q, p == Point(11, 2))
    shapes: Shape = Square(3.0)
    shapes.show()
    Shape("plain").show()
    for n in range(4):
        found = find(n)
        if found is None:
            print("none")
        else:
            print(found.x)
        try:
            print(parse(n))
        except ParseError as error:
            print("bad", error)
        finally:
            print("done")
    t = (1, "a", 2.5)
    a, b, c = t
    print(t, a, b, c, t[1])


if __name__ == "__main__":
    main()
