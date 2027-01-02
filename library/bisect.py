from collections.abc import Callable, Sequence

from typethon import inout, own

__all__ = ["bisect", "bisect_left", "bisect_right", "insort", "insort_left", "insort_right"]


def started(lo: int) -> int:
    if lo < 0:
        raise ValueError("lo must be non-negative")
    return lo


def bisect_left[T, X](a: Sequence[T], x: X, lo: int = 0, hi: int | None = None) -> int:
    low, high = started(lo), len(a) if hi is None else hi
    while low < high:
        mid = (low + high) // 2
        if a[mid] < x:
            low = mid + 1
        else:
            high = mid
    return low


def bisect_right[T, X](a: Sequence[T], x: X, lo: int = 0, hi: int | None = None) -> int:
    low, high = started(lo), len(a) if hi is None else hi
    while low < high:
        mid = (low + high) // 2
        if x < a[mid]:
            high = mid
        else:
            low = mid + 1
    return low


def bisect[T, X](a: Sequence[T], x: X, lo: int = 0, hi: int | None = None) -> int:
    return bisect_right(a, x, lo, hi)


def bisect_left__key[T, X, K](
    a: Sequence[T], x: X, lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]
) -> int:
    low, high = started(lo), len(a) if hi is None else hi
    while low < high:
        mid = (low + high) // 2
        if key(a[mid]) < x:
            low = mid + 1
        else:
            high = mid
    return low


def bisect_right__key[T, X, K](
    a: Sequence[T], x: X, lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]
) -> int:
    low, high = started(lo), len(a) if hi is None else hi
    while low < high:
        mid = (low + high) // 2
        if x < key(a[mid]):
            high = mid
        else:
            low = mid + 1
    return low


def bisect__key[T, X, K](
    a: Sequence[T], x: X, lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]
) -> int:
    return bisect_right__key(a, x, lo, hi, key=key)


def insort_left[T](a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None) -> None:
    a.insert(bisect_left(a, x, lo, hi), x)


def insort_right[T](a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None) -> None:
    a.insert(bisect_right(a, x, lo, hi), x)


def insort[T](a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None) -> None:
    a.insert(bisect_right(a, x, lo, hi), x)


def insort_left__key[T, K](
    a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]
) -> None:
    a.insert(bisect_left__key(a, key(x), lo, hi, key=key), x)


def insort_right__key[T, K](
    a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]
) -> None:
    a.insert(bisect_right__key(a, key(x), lo, hi, key=key), x)


def insort__key[T, K](
    a: inout[list[T]], x: own[T], lo: int = 0, hi: int | None = None, *, key: Callable[[T], K]
) -> None:
    a.insert(bisect_right__key(a, key(x), lo, hi, key=key), x)
