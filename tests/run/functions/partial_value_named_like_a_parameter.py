from collections.abc import Callable
from functools import partial


def scale(k: int, x: int) -> int:
    return k * 100 + x


def join(first: str, second: str) -> str:
    return first + second


base = 3
x = base * 2
six = partial(scale, x)


def main() -> None:
    x = 5
    five = partial(scale, x)
    table: dict[str, Callable[[int], int]] = {"five": five, "six": six}
    print(table["five"](8), table["six"](8), x)
    second = "a"
    joined = partial(join, second)
    parts: list[Callable[[str], str]] = [joined]
    second = "b"
    print(parts[0]("c"), second)


if __name__ == "__main__":
    main()
