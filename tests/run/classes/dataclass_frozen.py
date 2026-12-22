from dataclasses import dataclass


@dataclass(frozen=True)
class Point:
    x: int
    y: int = 0


@dataclass(frozen=True, slots=True, eq=True)
class Tag:
    label: str
    parts: tuple[int, int]


def shifted(p: Point, dx: int) -> Point:
    return Point(p.x + dx, p.y)


def total(points: list[Point]) -> int:
    t = 0
    for p in points:
        t += p.x + p.y
    return t


def main() -> None:
    p = Point(1, 2)
    q = shifted(p, 10)
    print(p, q)
    print(p == Point(1, 2), p == q)
    t = Tag("a", (1, 2))
    print(t, t == Tag("a", (1, 2)))
    print(total([Point(1, 2), shifted(q, 0), Point(5)]))
    ps = sorted([q, p, Point(0, 9)], key=lambda v: v.x)
    print(ps)


if __name__ == "__main__":
    main()
