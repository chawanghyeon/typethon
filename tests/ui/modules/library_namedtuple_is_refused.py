from collections import namedtuple

Point = namedtuple("Point", "x y")
Pair = namedtuple("Pair", ["left", "right"])


def main() -> None:
    p = Point(1, 2)
    q = Pair(3, 4)
    print(p, q, p.x + q.right)


if __name__ == "__main__":
    main()
