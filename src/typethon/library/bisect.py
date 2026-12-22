from __future__ import annotations

from collections.abc import Sequence

from typethon import inout


def bisect_left(a: Sequence[int], x: int, lo: int = 0, hi: int | None = None) -> int:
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


def bisect_right(a: Sequence[int], x: int, lo: int = 0, hi: int | None = None) -> int:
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


def bisect(a: Sequence[int], x: int, lo: int = 0, hi: int | None = None) -> int:
    return bisect_right(a, x, lo, hi)


def insort_left(a: inout[list[int]], x: int, lo: int = 0, hi: int | None = None) -> None:
    index = bisect_left(a, x, lo, hi)
    a.insert(index, x)


def insort_right(a: inout[list[int]], x: int, lo: int = 0, hi: int | None = None) -> None:
    index = bisect_right(a, x, lo, hi)
    a.insert(index, x)


def insort(a: inout[list[int]], x: int, lo: int = 0, hi: int | None = None) -> None:
    insort_right(a, x, lo, hi)


__all__ = ["bisect", "bisect_left", "bisect_right", "insort", "insort_left", "insort_right"]
