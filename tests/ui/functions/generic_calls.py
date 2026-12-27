from collections.abc import Callable
from typing import TypeVar

from typethon import borrow, own

T = TypeVar("T")
V = TypeVar("V")


def pair(a: own[T], b: own[T]) -> tuple[T, T]:
    return a, b


def first(xs: list[T]) -> borrow[T]:
    return xs[0]


def apply(f: Callable[[T], V], x: T) -> V:
    return f(x)


def grow(x: T, n: int) -> int:
    return 0 if n == 0 else grow([x], n - 1)


def maybe(x: T | None) -> int:
    return 0 if x is None else 1


def mixed() -> None:
    print(pair(1, "a"))


def not_a_list() -> None:
    print(first(5))


def broken_lambda() -> None:
    print(apply(lambda n: n + "a", 1))


def endless() -> None:
    print(grow(1, 3))


def only_none() -> None:
    print(maybe(None))


def main() -> None:
    mixed()
    not_a_list()
    broken_lambda()
    endless()
    only_none()


if __name__ == "__main__":
    main()
