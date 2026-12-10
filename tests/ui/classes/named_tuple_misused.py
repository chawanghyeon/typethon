from typing import NamedTuple


class Point(NamedTuple):
    x: int
    y: int = 0


def moved(p: Point) -> None:
    p.x = 5


def missing() -> Point:
    return Point()


def unknown(p: Point) -> int:
    return p.z


def main() -> None:
    p = Point(1)
    moved(p)
    print(missing(), unknown(p))


if __name__ == "__main__":
    main()
