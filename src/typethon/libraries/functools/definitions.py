from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import TypeVar

from typethon import own

T = TypeVar("T")
V = TypeVar("V")


def reduce(function: Callable[[T, T], T], xs: Iterable[T], /) -> T:
    total: list[T] = []
    for x in xs:
        if len(total) == 0:
            total.append(x)
        else:
            total[0] = function(total[0], x)
    if len(total) == 0:
        raise TypeError("reduce() of empty iterable with no initial value")
    return total.pop()


def reduce_with_initial(function: Callable[[V, T], V], xs: Iterable[T], /, initial: own[V]) -> V:
    total = initial
    for x in xs:
        total = function(total, x)
    return total


__all__ = ["reduce"]
