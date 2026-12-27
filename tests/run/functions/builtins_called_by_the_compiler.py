from collections.abc import Callable


def one(xs: list[int]) -> int:
    return 1


def lower(a: int, b: int) -> int:
    return a if a < b else b  # noqa: FURB136


def tail(xs: list[int], len: Callable[[list[int]], int]) -> list[int]:
    first, *rest = xs
    print(first, len(rest))
    return rest


def fixed(value: float, digits: int, max: Callable[[int, int], int]) -> str:
    return "%.*f" % (digits, value) + f" {max(1, 2)}"  # noqa: UP031


def smaller(pow: Callable[[int, int], int]) -> int:
    return pow(5, 3)


def longest(xs: list[int]) -> int:
    len = 0
    for x in xs:
        len = x if x > len else len  # noqa: FURB136
    first, *rest = xs
    print(first, rest)
    return len


class Shape:
    def label(self, type: str) -> str:
        return f"{self.__class__.__name__} {type}"


def within(xs: list[int]) -> str:
    def len(ys: list[int]) -> str:
        return f"{ys} counted"

    first, *rest = xs
    return f"{first} {len(rest)}"


def main() -> None:
    print(tail([5, 6, 7], one))
    print(fixed(2.71828, 3, lower))
    print(smaller(lower), longest([4, 9, 2]))
    print(Shape().label("round"), within([7, 8]))


if __name__ == "__main__":
    main()
