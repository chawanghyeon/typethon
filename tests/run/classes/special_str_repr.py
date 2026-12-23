from dataclasses import dataclass


class Point:
    def __init__(self, x: int, y: int) -> None:
        self.x: int = x
        self.y: int = y

    def __repr__(self) -> str:
        return f"Point({self.x}, {self.y})"


class Named:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __str__(self) -> str:
        return "named " + self.name

    def __repr__(self) -> str:
        return "<" + self.name + ">"


@dataclass
class Box:
    point: Point
    label: str


@dataclass
class Loud:
    n: int

    def __repr__(self) -> str:
        return "LOUD"


def main() -> None:
    p = Point(1, 2)
    n = Named("a")
    print(p, n, str(n), repr(n), f"{p} {n}")
    print([Point(1, 2), Point(3, 4)], {"k": Named("b")}, (Point(5, 6), Named("c")))
    maybe: Point | None = Point(7, 8)
    print(maybe, Box(Point(9, 9), "q"), Loud(3), [Loud(4)])
    print(str(p), repr(p))


if __name__ == "__main__":
    main()
