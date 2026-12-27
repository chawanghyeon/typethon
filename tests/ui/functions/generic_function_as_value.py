from collections.abc import Callable
from typing import TypeVar

from typethon import own

T = TypeVar("T")
R = TypeVar("R")


def same(x: own[T]) -> T:
    return x


def mapped(f: Callable[[T], R], xs: list[T]) -> list[R]:
    return [f(x) for x in xs]


def applied(f: Callable[[int], int], n: int) -> int:
    return f(n)


def to_generic() -> None:
    print(mapped(same, [1, 2]))


def to_plain() -> None:
    print(applied(same, 1))


def main() -> None:
    to_generic()
    to_plain()


if __name__ == "__main__":
    main()
