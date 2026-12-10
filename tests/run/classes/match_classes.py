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
class Square(Rect):
    filled: bool


@dataclass
class Point:
    x: int
    y: int


@dataclass
class Box:
    item: Shape
    count: int


def inside(b: Box) -> str:
    match b:
        case Box(item=Circle(r=r), count=1):
            return f"one circle {r}"
        case Box(item=Circle(name=n)):
            return f"circles {n}"
        case Box(count=c):
            return f"{c} shapes"


def maybe_circle(s: Shape | None) -> str:
    match s:
        case Circle(r=r):
            return f"circle {r}"
        case Shape():
            return "shape"
        case None:
            return "nothing"


def area(s: Shape) -> int:
    match s:
        case Circle(r=0):
            return 0
        case Circle(_, r):
            return 3 * r * r
        case Square(filled=True, w=w):
            return w * w
        case Rect(w=w, h=h):
            return w * h
        case Shape():
            return -1


def label(s: Shape | None) -> str:
    match s:
        case None:
            return "nothing"
        case Circle(name="unit", r=1):
            return "unit circle"
        case Circle(name=n):
            return f"circle {n}"
        case Shape(name=n):
            return f"shape {n}"


def where(p: Point) -> str:
    match p:
        case Point(0, 0):
            return "origin"
        case Point(x=0, y=y):
            return f"on the y axis at {y}"
        case Point(x, y) if x == y:
            return f"diagonal {x}"
        case Point(x, y):
            return f"{x},{y}"


def pair(t: tuple[Point, int]) -> str:
    match t:
        case (Point(0, _), n):
            return f"x zero {n}"
        case (Point(x, _), n):
            return f"x {x} {n}"


def main() -> None:
    shapes: list[Shape] = [Circle("c", 0), Circle("d", 2), Square("s", 3, 3, True), Square("t", 3, 3, False)]
    shapes.append(Rect("r", 2, 5))
    shapes.append(Shape("plain"))
    for s in shapes:
        print(area(s))
    print(label(None), label(Circle("unit", 1)), label(Circle("big", 9)), label(Rect("r", 1, 1)))
    for p in [Point(0, 0), Point(0, 4), Point(2, 2), Point(1, 3)]:
        print(where(p))
    print(pair((Point(0, 1), 5)), pair((Point(7, 1), 6)))
    print(inside(Box(Circle("a", 2), 1)), inside(Box(Circle("b", 3), 2)), inside(Box(Shape("s"), 4)))
    print(maybe_circle(Circle("c", 1)), maybe_circle(Shape("s")), maybe_circle(None))
    origin = Point(3, 4)
    match origin:
        case Point(x, y):
            print("unpacked")
    print(x + y)


if __name__ == "__main__":
    main()
