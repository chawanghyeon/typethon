from typing import TypeVar

__all__ = ["first", "head"]

T = TypeVar("T")


def first(xs: list[T]) -> T:
    return xs[0]


def head(xs: list[int]) -> int:
    return first(xs)
