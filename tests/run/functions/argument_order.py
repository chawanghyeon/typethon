from dataclasses import dataclass

from typethon import inout


@dataclass
class Point:
    x: int
    y: int = 0

    def moved(self, dx: int, dy: int = 0) -> "Point":
        return Point(self.x + dx, self.y + dy)


def g(n: int) -> int:
    print("g", n)
    return n


def side(text: str) -> str:
    print("side", text)
    return str(text)


def inc(n: inout[int]) -> int:
    n += 1
    return n


def f(a: int, b: int, c: int = 7) -> None:
    print(a, b, c)


def main() -> None:
    f(b=g(1), a=g(2))
    f(g(3), c=g(4), b=g(5))
    n = 1
    f(b=n, a=inc(n))
    print(Point(y=g(6), x=g(7)))
    print(Point(1).moved(dy=g(8), dx=g(9)))
    print("x", "y", end=side("!\n"), sep=side("-"))
    for i, word in enumerate([side("a"), side("b")], g(10)):
        print(i, word)


if __name__ == "__main__":
    main()
