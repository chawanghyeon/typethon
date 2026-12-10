from typing import NamedTuple


class Point(NamedTuple):
    x: int
    y: int


def either(v: Point | tuple[int, int]) -> int:
    return v[0]


def main() -> None:
    print(either(Point(1, 2)))


if __name__ == "__main__":
    main()
