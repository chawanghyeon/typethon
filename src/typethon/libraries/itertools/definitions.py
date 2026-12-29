from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator
from typing import Self, TypeVar

from typethon import inout, own

T = TypeVar("T")
U = TypeVar("U")
K = TypeVar("K")
V = TypeVar("V")


def chain(first: Iterable[T], second: Iterable[T], /) -> Iterator[T]:
    for x in first:
        yield x
    for x in second:
        yield x


def chain_three(first: Iterable[T], second: Iterable[T], third: Iterable[T], /) -> Iterator[T]:
    for x in first:
        yield x
    for x in second:
        yield x
    for x in third:
        yield x


def chain_four(first: Iterable[T], second: Iterable[T], third: Iterable[T], fourth: Iterable[T], /) -> Iterator[T]:
    for x in first:
        yield x
    for x in second:
        yield x
    for x in third:
        yield x
    for x in fourth:
        yield x


def chain__from_iterable(iterables: Collection[list[T]], /) -> Iterator[T]:
    for items in iterables:
        for x in items:
            yield x


def pairwise(xs: Collection[T], /) -> Iterator[tuple[T, T]]:
    for i in range(1, len(xs)):
        yield xs[i - 1], xs[i]


def product(first: Collection[T], second: Collection[U], /) -> Iterator[tuple[T, U]]:
    for x in first:
        for y in second:
            yield x, y


def product_three(first: Collection[T], second: Collection[U], third: Collection[V], /) -> Iterator[tuple[T, U, V]]:
    for x in first:
        for y in second:
            for z in third:
                yield x, y, z


def product_twice(xs: Collection[T], /) -> Iterator[tuple[T, T]]:
    for x in xs:
        for y in xs:
            yield x, y


def product_thrice(xs: Collection[T], /) -> Iterator[tuple[T, T, T]]:
    for x in xs:
        for y in xs:
            for z in xs:
                yield x, y, z


def islice_stop(stop: int | None) -> int | None:
    if stop is not None and stop < 0:
        raise ValueError("Stop argument for islice() must be None or an integer: 0 <= x <= sys.maxsize.")
    return stop


def islice(xs: Collection[T], stop: int | None, /) -> Iterator[T]:
    islice_stop(stop)
    end = len(xs) if stop is None else min(stop, len(xs))
    for i in range(end):
        yield xs[i]


def islice_first(stop: int | None) -> Iterator[bool]:
    islice_stop(stop)
    at = 0
    while stop is None or at < stop:
        yield True
        at += 1


def islice_bound(at: int | None) -> int | None:
    if at is not None and at < 0:
        raise ValueError("Indices for islice() must be None or an integer: 0 <= x <= sys.maxsize.")
    return at


def islice_step(step: int | None) -> int | None:
    if step is not None and step < 1:
        raise ValueError("Step for islice() must be a positive integer or None.")
    return step


def islice_steps(start: int | None, stop: int | None, step: int | None) -> tuple[int, int]:
    first, _, by = islice_bound(start), islice_bound(stop), islice_step(step)
    return 0 if first is None else first, 1 if by is None else by


def islice_range(xs: Collection[T], start: int | None, stop: int | None, step: int | None = None, /) -> Iterator[T]:
    first, by = islice_steps(start, stop, step)
    last = len(xs) if stop is None else min(stop, len(xs))
    for i in range(first, last, by):
        yield xs[i]


def islice_picks(start: int | None, stop: int | None, step: int | None = None) -> Iterator[bool]:
    first, by = islice_steps(start, stop, step)
    at = 0
    while stop is None or at < max(first, stop):
        yield at >= first and (at - first) % by == 0
        at += 1


def tee_items(xs: Iterable[T]) -> Iterator[T]:
    for x in xs:
        yield x


def count(start: int = 0, step: int = 1) -> Iterator[int]:
    n = start
    while True:
        yield n
        n += step


class count_object:
    def __init__(self, start: int = 0, step: int = 1) -> None:
        self.at: int = start
        self.step: int = step

    def __iter__(self) -> Self:
        return self

    def __next__(self: inout[Self]) -> int:
        n = self.at
        self.at += self.step
        return n

    def __repr__(self) -> str:
        return f"count({self.at})" if self.step == 1 else f"count({self.at}, {self.step})"


def cycle(xs: Collection[T], /) -> Iterator[T]:
    if len(xs) == 0:
        return
    while True:
        for x in xs:
            yield x


def repeat(object: T, times: int | None = None) -> Iterator[T]:
    if times is None:
        while True:
            yield object
    else:
        for _ in range(times):
            yield object


def accumulate(iterable: Collection[T], func: Callable[[T, T], T]) -> Iterator[T]:
    total: list[T] = []
    for i in range(len(iterable)):
        if i == 0:
            total.append(iterable[0])
        else:
            total[0] = func(total[0], iterable[i])
        yield total[0]


def accumulate_from(iterable: Collection[T], func: Callable[[V, T], V], *, initial: own[V]) -> Iterator[V]:
    total = [initial]
    yield total[0]
    for x in iterable:
        total[0] = func(total[0], x)
        yield total[0]


def accumulate_sum(iterable: Collection[T]) -> Iterator[T]:
    total: list[T] = []
    for x in iterable:
        if total:
            total[0] = total[0] + x
        else:
            total.append(x)
        yield total[0]


def accumulate_sum_from(iterable: Collection[T], *, initial: own[V]) -> Iterator[V]:
    total = [initial]
    yield total[0]
    for x in iterable:
        total[0] = total[0] + x
        yield total[0]


def takewhile(predicate: Callable[[T], bool], xs: Collection[T], /) -> Iterator[T]:
    for x in xs:
        if not predicate(x):
            break
        yield x


def dropwhile(predicate: Callable[[T], bool], xs: Collection[T], /) -> Iterator[T]:
    dropping = True
    for x in xs:
        if dropping and not predicate(x):
            dropping = False
        if not dropping:
            yield x


def zip_longest(first: Collection[T], second: Collection[T], /, fillvalue: T) -> Iterator[tuple[T, T]]:
    for i in range(max(len(first), len(second))):
        x = first[i] if i < len(first) else fillvalue
        y = second[i] if i < len(second) else fillvalue
        yield x, y


def zip_longest_none(first: Collection[T], second: Collection[U], /) -> Iterator[tuple[T | None, U | None]]:
    for i in range(max(len(first), len(second))):
        x = first[i] if i < len(first) else None
        y = second[i] if i < len(second) else None
        yield x, y


def zip_longest_three(
    first: Collection[T], second: Collection[T], third: Collection[T], /, fillvalue: T
) -> Iterator[tuple[T, T, T]]:
    longest = max(len(first), len(second))
    for i in range(max(longest, len(third))):
        x = first[i] if i < len(first) else fillvalue
        y = second[i] if i < len(second) else fillvalue
        z = third[i] if i < len(third) else fillvalue
        yield x, y, z


def zip_longest_three_none(
    first: Collection[T], second: Collection[U], third: Collection[V], /
) -> Iterator[tuple[T | None, U | None, V | None]]:
    longest = max(len(first), len(second))
    for i in range(max(longest, len(third))):
        x = first[i] if i < len(first) else None
        y = second[i] if i < len(second) else None
        z = third[i] if i < len(third) else None
        yield x, y, z


def starmap(function: Callable[[T, U], V], pairs: Collection[tuple[T, U]], /) -> Iterator[V]:
    for left, right in pairs:
        yield function(left, right)


def filterfalse(predicate: Callable[[T], bool], xs: Collection[T], /) -> Iterator[T]:
    for x in xs:
        if not predicate(x):
            yield x


def compress(data: Collection[T], selectors: Collection[bool]) -> Iterator[T]:
    for i in range(min(len(data), len(selectors))):
        if selectors[i]:
            yield data[i]


def groupby(iterable: Collection[T], key: Callable[[T], K]) -> Iterator[tuple[K, list[T]]]:
    keys = [key(iterable[i]) for i in range(min(1, len(iterable)))]
    start = 0
    while start < len(iterable):
        end = start + 1
        while end < len(iterable):
            keys.append(key(iterable[end]))
            if keys[end] == keys[start]:
                end += 1
            else:
                break
        yield keys[start], [iterable[i] for i in range(start, end)]
        start = end


def groupby_values(iterable: Collection[T]) -> Iterator[tuple[T, list[T]]]:
    start = 0
    while start < len(iterable):
        end = start + 1
        while end < len(iterable) and iterable[end] == iterable[start]:
            end += 1
        yield iterable[start], [iterable[i] for i in range(start, end)]
        start = end


def taken(r: int) -> int:
    if r < 0:
        raise ValueError("r must be non-negative")
    return r


def taken_or_all(r: int | None) -> int | None:
    return None if r is None else taken(r)


def batch_size(n: int) -> int:
    if n < 1:
        raise ValueError("n must be at least one")
    return n


def combinations(iterable: Collection[T], r: int) -> Iterator[tuple[T, ...]]:
    n = len(iterable)
    taken(r)
    if r > n:
        return
    indices = list(range(r))
    yield tuple([iterable[k] for k in indices])
    while True:
        i = r - 1
        while i >= 0 and indices[i] == i + n - r:
            i -= 1
        if i < 0:
            return
        indices[i] += 1
        for j in range(i + 1, r):
            indices[j] = indices[j - 1] + 1
        yield tuple([iterable[k] for k in indices])


def combinations_with_replacement(iterable: Collection[T], r: int) -> Iterator[tuple[T, ...]]:
    n = len(iterable)
    taken(r)
    if n == 0 and r > 0:
        return
    indices = [0] * r
    yield tuple([iterable[k] for k in indices])
    while True:
        i = r - 1
        while i >= 0 and indices[i] == n - 1:
            i -= 1
        if i < 0:
            return
        top = indices[i] + 1
        for j in range(i, r):
            indices[j] = top
        yield tuple([iterable[k] for k in indices])


def permutations(iterable: Collection[T], r: int | None = None) -> Iterator[tuple[T, ...]]:
    n = len(iterable)
    size = taken(n if r is None else r)
    if size > n:
        return
    indices = list(range(n))
    cycles = list(range(n, n - size, -1))
    yield tuple([iterable[k] for k in indices[:size]])
    while n > 0:
        for i in reversed(range(size)):
            cycles[i] -= 1
            if cycles[i] == 0:
                moved = indices.pop(i)
                indices.append(moved)
                cycles[i] = n - i
            else:
                j = cycles[i]
                indices[i], indices[n - j] = indices[n - j], indices[i]
                yield tuple([iterable[k] for k in indices[:size]])
                break
        else:
            return


def batched(iterable: Collection[T], n: int) -> Iterator[tuple[T, ...]]:
    batch_size(n)
    for start in range(0, len(iterable), n):
        yield tuple([iterable[k] for k in range(start, min(start + n, len(iterable)))])


__all__ = [
    "accumulate",
    "batched",
    "chain",
    "chain__from_iterable",
    "combinations",
    "combinations_with_replacement",
    "compress",
    "count",
    "cycle",
    "dropwhile",
    "filterfalse",
    "groupby",
    "islice",
    "pairwise",
    "permutations",
    "product",
    "repeat",
    "starmap",
    "takewhile",
    "zip_longest",
]
