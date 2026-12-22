import shared
from shared import Color, Point, first


def check(xs: list[int]) -> int:
    if len(xs) > shared.LIMIT:
        raise shared.Missing("too many")
    return first(xs)


def main() -> None:
    print(Color.RED, shared.Color.BLUE, Point(1), shared.Point(2, 3))
    print(first([1.5, 2.5]), check([7, 8]))
    try:
        check([1, 2, 3, 4])
    except shared.Missing as e:
        print("caught", e)


if __name__ == "__main__":
    main()
