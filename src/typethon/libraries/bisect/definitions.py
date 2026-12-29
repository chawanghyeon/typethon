from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

from typethon import inout, own

T = TypeVar("T")
K = TypeVar("K")


def bisect_left(a: Sequence[T], x: T, lo: int = 0, hi: int | None = None) -> int:
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if a[mid] < x:
            low = mid + 1
        else:
            high = mid
    return low


def bisect_right(a: Sequence[T], x: T, lo: int = 0, hi: int | None = None) -> int:
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if x < a[mid]:
            high = mid
        else:
            low = mid + 1
    return low


def bisect(a: Sequence[T], x: T, lo: int = 0, hi: int | None = None) -> int:
    return bisect_right(a, x, lo, hi)


def bisect_left_number(a: Sequence[T], x: K, lo: int = 0, hi: int | None = None) -> int:
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if a[mid] < x:
            low = mid + 1
        else:
            high = mid
    return low


def bisect_right_number(a: Sequence[T], x: K, lo: int = 0, hi: int | None = None) -> int:
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if x < a[mid]:
            high = mid
        else:
            low = mid + 1
    return low


def bisect_number(a: Sequence[T], x: K, lo: int = 0, hi: int | None = None) -> int:
    return bisect_right_number(a, x, lo, hi)


def bisect_left_key(a: Sequence[T], x: K, lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]) -> int:
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if key(a[mid]) < x:
            low = mid + 1
        else:
            high = mid
    return low


def bisect_right_key(a: Sequence[T], x: K, lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]) -> int:
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if x < key(a[mid]):
            high = mid
        else:
            low = mid + 1
    return low


def bisect_key(a: Sequence[T], x: K, lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]) -> int:
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if x < key(a[mid]):
            high = mid
        else:
            low = mid + 1
    return low


def insort_left(a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None) -> None:
    index = bisect_left(a, x, lo, hi)
    a.insert(index, x)


def insort_right(a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None) -> None:
    index = bisect_right(a, x, lo, hi)
    a.insert(index, x)


def insort(a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None) -> None:
    insort_right(a, x, lo, hi)


def insort_left_key(a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]) -> None:
    wanted = key(x)
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if key(a[mid]) < wanted:
            low = mid + 1
        else:
            high = mid
    a.insert(low, x)


def insort_right_key(
    a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]
) -> None:
    wanted = key(x)
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if wanted < key(a[mid]):
            high = mid
        else:
            low = mid + 1
    a.insert(low, x)


def insort_key(a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]) -> None:
    wanted = key(x)
    if lo < 0:
        raise ValueError("lo must be non-negative")
    high = len(a) if hi is None else hi
    low = lo
    while low < high:
        mid = (low + high) // 2
        if wanted < key(a[mid]):
            high = mid
        else:
            low = mid + 1
    a.insert(low, x)


__all__ = ["bisect", "bisect_left", "bisect_right", "insort", "insort_left", "insort_right"]
