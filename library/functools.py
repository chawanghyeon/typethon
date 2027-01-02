from collections.abc import Callable, Iterable
from typing import NamedTuple, Self

from typethon import borrow, inout, own

__all__ = ["cache", "lru_cache", "partial", "reduce", "total_ordering", "wraps"]
__lacks__ = {
    "cached_property": "work the value out in `__init__`, or write a method that keeps it in a field and takes `self: inout[Self]`",
    "partialmethod": "write the method, and call the other one in it",
    "singledispatch": "write one function that takes a union, and tell its members apart with `isinstance`",
    "singledispatchmethod": "write one method that takes a union, and tell its members apart with `isinstance`",
    "update_wrapper": "decorate the inner function with `@wraps(func)`",
}


def wraps() -> None:
    return None


@binds
def partial() -> None:
    return None


def reduce__2[T](function: Callable[[T, T], T], iterable: Iterable[T], /) -> T:
    total: list[T] = []
    for item in iterable:
        if total:
            total.append(function(total.pop(), item))
        else:
            total.append(item)
    if not total:
        raise TypeError("reduce() of empty iterable with no initial value")
    return total.pop()


def reduce[T, V](function: Callable[[V, T], V], iterable: Iterable[T], initial: own[V], /) -> V:
    total = initial
    for item in iterable:
        total = function(total, item)
    return total


class CacheInfo(NamedTuple):
    hits: int
    misses: int
    maxsize: int | None
    currsize: int


class Rows[K, V]:
    def __init__(self, maxsize: int | None) -> None:
        self.maxsize: int | None = maxsize
        self.places: dict[K, int] = {}
        self.keys: list[K] = []
        self.values: list[Raw[V]] = []
        self.before: list[int] = [0]
        self.after: list[int] = [0]
        self.hits: int = 0
        self.misses: int = 0
        self.last: int = 0

    def unlink(self: inout[Self], at: int) -> None:
        before, after = self.before[at], self.after[at]
        self.after[before] = after
        self.before[after] = before

    def put_last(self: inout[Self], at: int) -> None:
        before = self.before[0]
        self.after[before] = at
        self.before[at] = before
        self.after[at] = 0
        self.before[0] = at

    def put(self: inout[Self], key: K, value: own[V]) -> None:
        most = self.maxsize
        if key in self.places:
            self.last = self.places[key]
            return
        if most is not None and 0 < most <= len(self.values):
            at = self.after[0]
            self.unlink(at)
            del self.places[self.keys[at - 1]]
            self.keys[at - 1] = key
            raw_drop(self.values[at - 1], 0)
        else:
            self.keys.append(key)
            self.values.append(raw_new(1))
            self.before.append(0)
            self.after.append(0)
            at = len(self.values)
        raw_put(self.values[at - 1], 0, value)
        self.places[key] = at
        self.put_last(at)
        self.last = at

    def clear(self: inout[Self]) -> None:
        for value in self.values:
            raw_drop(value, 0)
            raw_free(value)
        self.places.clear()
        self.keys.clear()
        self.values.clear()
        self.before = [0]
        self.after = [0]
        self.hits = 0
        self.misses = 0


class Kept[K, V]:
    def __init__(self, maxsize: int | None) -> None:
        self.rows: Raw[Rows[K, V]] = raw_new(1)
        raw_put(self.rows, 0, Rows[K, V](maxsize))

    def __del__(self: inout[Self]) -> None:
        raw_at(self.rows, 0).clear()
        raw_drop(self.rows, 0)
        raw_free(self.rows)

    def raw_has(self, key: K) -> bool:
        rows = raw_at(self.rows, 0)
        at = rows.places.get(key, 0)
        if at == 0 or rows.maxsize == 0:
            rows.misses += 1
            return False
        rows.hits += 1
        rows.unlink(at)
        rows.put_last(at)
        rows.last = at
        return True

    def raw_last(self) -> borrow[V]:
        rows = raw_at(self.rows, 0)
        return raw_at(rows.values[rows.last - 1], 0)

    def cache_info(self) -> CacheInfo:
        rows = raw_at(self.rows, 0)
        count = 0 if rows.maxsize == 0 else len(rows.values)
        return CacheInfo(rows.hits, rows.misses, rows.maxsize, count)


class cache[K, V](Kept[K, V]):
    def __init__(self) -> None:
        super().__init__(None)

    def raw_keep(self, key: K, value: own[V]) -> None:
        raw_at(self.rows, 0).put(key, value)

    def cache_clear(self) -> None:
        emptied(self.rows)


class lru_cache[K, V](Kept[K, V]):
    def __init__(self, maxsize: int | None = 128) -> None:
        super().__init__(maxsize if maxsize is None else max(maxsize, 0))

    def raw_keep(self, key: K, value: own[V]) -> None:
        if key is not None and not raw_shares(raw_at(self.rows, 0).values[0]):
            raw_lacks(
                "`lru_cache` drops a result while the program may still hold it, so it keeps results that never change",
                "decorate the function with `@cache`, which keeps every result, or return a tuple or a text",
            )
        raw_at(self.rows, 0).put(key, value)

    def cache_clear(self) -> None:
        emptied(self.rows)


def emptied[K, V](rows: Raw[Rows[K, V]]) -> None:
    if not raw_shares(raw_at(rows, 0).values[0]):
        raw_lacks(
            "`cache_clear` drops results that the program may still hold",
            "return a tuple or a text from the function, which each caller gets as its own",
        )
    raw_at(rows, 0).clear()


class total_ordering:
    pass


class total_ordering____lt__:
    def __gt__(self, other: Self) -> bool:
        return not self < other and self != other

    def __le__(self, other: Self) -> bool:
        return self < other or self == other

    def __ge__(self, other: Self) -> bool:
        return not self < other


class total_ordering____le__:
    def __ge__(self, other: Self) -> bool:
        return not self <= other or self == other

    def __lt__(self, other: Self) -> bool:
        return self <= other and self != other

    def __gt__(self, other: Self) -> bool:
        return not self <= other


class total_ordering____gt__:
    def __lt__(self, other: Self) -> bool:
        return not (self > other or self == other)

    def __ge__(self, other: Self) -> bool:
        return self > other or self == other

    def __le__(self, other: Self) -> bool:
        return not self > other


class total_ordering____ge__:
    def __le__(self, other: Self) -> bool:
        return not self >= other or self == other

    def __gt__(self, other: Self) -> bool:
        return self >= other and self != other

    def __lt__(self, other: Self) -> bool:
        return not self >= other
