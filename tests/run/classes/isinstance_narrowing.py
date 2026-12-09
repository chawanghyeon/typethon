import copy
from dataclasses import dataclass

from typethon import inout, own


@dataclass
class Shape:
    name: str

    def area(self) -> float:
        return 0.0


@dataclass
class Circle(Shape):
    radius: float

    def area(self) -> float:
        return 3.0 * self.radius * self.radius


@dataclass
class Rect(Shape):
    w: float
    h: float

    def area(self) -> float:
        return self.w * self.h

    def corners(self) -> int:
        return 4


@dataclass
class Square(Rect):
    def area(self) -> float:
        return self.w * self.w

    def corners(self) -> int:
        return 4 + len(self.name)


def describe(s: Shape) -> str:
    if isinstance(s, Circle):
        return f"circle r={s.radius}"
    if isinstance(s, Square):
        return f"square {s.w} corners={s.corners()}"
    if not isinstance(s, Rect):
        return "plain " + s.name
    return f"rect {s.w}x{s.h} corners={s.corners()}"


def widen(s: inout[Shape]) -> None:
    if isinstance(s, Rect):
        s.w += 1.0
    elif isinstance(s, Circle):
        s.radius *= 2.0


def first_rect(shapes: list[Shape]) -> Rect | None:
    for s in shapes:
        if isinstance(s, Rect):
            return copy.deepcopy(s)
    return None


def keep_round(s: Shape, kept: inout[list[Shape]]) -> None:
    kept.append(copy.deepcopy(s))


def pick(shapes: list[Shape], wanted: str) -> Shape:
    for s in shapes:
        if s.name == wanted:
            return copy.deepcopy(s)
    return Shape("none")


def largest(s: own[Shape], other: own[Shape]) -> Shape:
    if isinstance(s, Rect) and s.w > 2.0:
        return s
    return other


def main() -> None:
    shapes: list[Shape] = [Circle("c", 1.0), Rect("r", 2.0, 3.0), Square("sq", 2.0, 2.0), Shape("s")]
    print([describe(s) for s in shapes])
    for i in range(len(shapes)):
        widen(shapes[i])
    print([round(s.area(), 2) for s in shapes])
    r = first_rect(shapes)
    print(r, isinstance(shapes[2], Rect), isinstance(shapes[0], Rect))
    kept: list[Shape] = []
    for s in shapes:
        if isinstance(s, Circle) or isinstance(s, Square):
            keep_round(s, kept)
    print(kept)
    one = pick(shapes, "sq")
    n = 0 if not isinstance(one, Rect) else one.corners()
    print(n, isinstance(one, Square) and one.w > 1.0)
    big = largest(Square("b", 5.0, 5.0), Shape("x"))
    print(big, largest(Rect("t", 1.0, 1.0), Circle("o", 2.0)))
    maybe: Shape | None = pick(shapes, "c")
    if maybe is not None and isinstance(maybe, Circle):
        maybe.radius = 9.0
    print(maybe)


if __name__ == "__main__":
    main()
