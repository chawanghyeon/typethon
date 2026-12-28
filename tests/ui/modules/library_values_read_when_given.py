from collections.abc import Callable
from functools import partial

COUNT: int = 1


def add(a: int, b: int) -> int:
    return a + b


def change() -> None:
    global COUNT
    COUNT = 2


def tables() -> list[Callable[[int], int]]:
    return [f for f in [partial(add, COUNT)]]


def main() -> None:
    change()
    print(len(tables()))


if __name__ == "__main__":
    main()
