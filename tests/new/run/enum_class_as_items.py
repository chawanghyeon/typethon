from collections.abc import Callable
from enum import Enum, IntEnum


class Color(Enum):
    RED = "r"
    BLUE = "b"


class Size(IntEnum):
    SMALL = 1
    LARGE = 5


def total(first: int, *rest: int, start: int = 10) -> int:
    return first + sum(rest) + start


def apply(f: Callable[[int, int], int]) -> int:
    return f(1, 2)


def main() -> None:
    print(tuple(Color), len(Size), max(Size), list(reversed(Color)))
    print(dict.fromkeys(Size, 0), sum(Size))
    ages = {"ann": 3, "bob": 4}
    pairs = iter(ages.items())
    print(next(pairs), list(pairs))
    print(apply(total))


if __name__ == "__main__":
    main()
