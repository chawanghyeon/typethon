from collections import namedtuple

LIMIT = 3; Point = namedtuple("Point", "x y")


def main() -> None:
    print(Point(1, 2), LIMIT)


if __name__ == "__main__":
    main()
