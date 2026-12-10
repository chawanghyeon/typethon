from typing import NamedTuple


class Point(NamedTuple):
    x: int
    y: int = 0


class Entry(NamedTuple):
    name: str
    at: Point
    tags: tuple[str, ...] = ()


def shifted(p: Point, dx: int) -> Point:
    return Point(p.x + dx, p.y)


def main() -> None:
    p = Point(1, 2)
    q = Point(x=3)
    print(p, q, p.x, p[1], q[-1], len(p))
    print(p == Point(1, 2), p != q, p < q, sorted([q, p, Point(0, 9)]))
    x, y = p
    print(x, y, shifted(p, 10), p)
    seen = {p: "p", q: "q"}
    print(seen[Point(1, 2)], Point(3, 0) in seen, {p, Point(1, 2), q})
    e = Entry("e", p, ("a", "b"))
    print(e, e.at.y, e.tags[1], Entry("f", q))
    points = [Point(i, i * i) for i in range(3)]
    for a, b in points:
        print(a + b)
    print(points[-1], [pt.y for pt in points], f"{p}", str(q), repr(e))
    copied = p
    print(copied, p)


if __name__ == "__main__":
    main()
