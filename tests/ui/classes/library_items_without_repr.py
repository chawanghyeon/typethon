import argparse
from collections import deque


class Point:
    def __init__(self, x: int) -> None:
        self.x: int = x


def point(text: str) -> Point:
    return Point(int(text))


def main() -> None:
    held: deque[Point] = deque()
    held.append(Point(1))
    print(held)
    print([held], f"{held}")
    rows: deque[deque[Point]] = deque()
    print(repr(rows))
    shown()


def shown() -> None:
    parser = argparse.ArgumentParser(prog="plot")
    parser.add_argument("--at", type=point, required=True)
    print(parser.parse_args(["--at", "3"]))


if __name__ == "__main__":
    main()
