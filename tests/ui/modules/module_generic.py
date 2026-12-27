from typing import TypeVar

from typethon import borrow

__all__ = ["first", "head"]

T = TypeVar("T")


def first(xs: list[T]) -> borrow[T]:
    return xs[0]


def head(xs: list[int]) -> int:
    return first(xs)
