from collections.abc import Callable, Iterable, Iterator
from typing import Self

from typethon import inout, own

__all__ = [
    "accumulate",
    "batched",
    "chain",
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
__lacks__ = {
    "tee": "make a list of the items once, `items = list(...)`, and loop over it as often as needed",
}


def chain[T](*iterables: Iterable[T]) -> Iterator[T]:
    for items in iterables:
        yield from items


def chain__1[T](first: Iterable[T]) -> Iterator[T]:
    yield from first


def chain__2[T](first: Iterable[T], second: Iterable[T]) -> Iterator[T]:
    yield from first
    yield from second


def chain__3[T](first: Iterable[T], second: Iterable[T], third: Iterable[T]) -> Iterator[T]:
    yield from first
    yield from second
    yield from third


def chain__4[T](
    first: Iterable[T], second: Iterable[T], third: Iterable[T], fourth: Iterable[T]
) -> Iterator[T]:
    yield from first
    yield from second
    yield from third
    yield from fourth


def chain__from_iterable[T, S: Iterable[T]](iterables: Iterable[S]) -> Iterator[T]:
    for items in iterables:
        yield from items


def count(start: int = 0, step: int = 1) -> Iterator[int]:
    at = start
    while True:
        yield at
        at += step


def count__1[N: (int, float)](start: N) -> Iterator[N]:
    at = start
    while True:
        yield at
        at += 1


def count__2[N: (int, float)](start: N, step: N) -> Iterator[N]:
    at = start
    while True:
        yield at
        at += step


def cycle[T](iterable: Iterable[T]) -> Iterator[T]:
    saved: list[T] = []
    for item in iterable:
        saved.append(item)
        yield item
    while saved:
        yield from saved


def repeat[T](object: T) -> Iterator[T]:
    while True:
        yield object


def repeat__2[T](object: T, times: int) -> Iterator[T]:
    for _ in range(times):
        yield object


def repeat__times[T](object: T, times: int) -> Iterator[T]:
    for _ in range(times):
        yield object


def accumulate[T](iterable: Iterable[T]) -> Iterator[T]:
    held: list[T] = []
    for item in iterable:
        if held:
            held[0] = held[0] + item
        else:
            held.append(item)
        yield held[0]


def accumulate__2[T](iterable: Iterable[T], func: Callable[[T, T], T]) -> Iterator[T]:
    held: list[T] = []
    for item in iterable:
        if held:
            held[0] = func(held[0], item)
        else:
            held.append(item)
        yield held[0]


def accumulate__func[T](iterable: Iterable[T], func: Callable[[T, T], T]) -> Iterator[T]:
    yield from accumulate__2(iterable, func)


def accumulate__1_initial[T, A](iterable: Iterable[T], *, initial: A) -> Iterator[A]:
    total = initial
    yield total
    for item in iterable:
        total = total + item
        yield total


def accumulate__2_initial[T, A](
    iterable: Iterable[T], func: Callable[[A, T], A], *, initial: A
) -> Iterator[A]:
    total = initial
    yield total
    for item in iterable:
        total = func(total, item)
        yield total


def takewhile[T, R](predicate: Callable[[T], R], iterable: Iterable[T]) -> Iterator[T]:
    for item in iterable:
        if not predicate(item):
            return
        yield item


def dropwhile[T, R](predicate: Callable[[T], R], iterable: Iterable[T]) -> Iterator[T]:
    is_dropping = True
    for item in iterable:
        if is_dropping and predicate(item):
            continue
        is_dropping = False
        yield item


def filterfalse[T, R](predicate: Callable[[T], R], iterable: Iterable[T]) -> Iterator[T]:
    for item in iterable:
        if not predicate(item):
            yield item


def compress[T, S](data: Iterable[T], selectors: Iterable[S]) -> Iterator[T]:
    for item, is_wanted in zip(data, selectors):
        if is_wanted:
            yield item


def starmap[T, U, R](function: Callable[[T, U], R], iterable: Iterable[tuple[T, U]]) -> Iterator[R]:
    for first, second in iterable:
        yield function(first, second)


def pairwise[T](iterable: Iterable[T]) -> Iterator[tuple[T, T]]:
    last: list[T] = []
    for item in iterable:
        if last:
            yield last[0], item
            last[0] = item
        else:
            last.append(item)


class Group[T]:
    def __init__(self, items: own[list[T]]) -> None:
        items.reverse()
        self.left: list[T] = items

    def __iter__(self: inout[Self]) -> Iterator[T]:
        while self.left:
            yield self.left.pop()

    def __next__(self: inout[Self]) -> T:
        if not self.left:
            raise StopIteration
        return self.left.pop()


def groupby[T](iterable: Iterable[T]) -> Iterator[tuple[T, Group[T]]]:
    items: list[T] = []
    for item in iterable:
        if items and items[0] != item:
            first = items[0]
            yield first, Group(items)
            items = []
        items.append(item)
    if items:
        first = items[0]
        yield first, Group(items)


def groupby__2[T, K](iterable: Iterable[T], key: Callable[[T], K]) -> Iterator[tuple[K, Group[T]]]:
    keys: list[K] = []
    items: list[T] = []
    for item in iterable:
        found = key(item)
        if keys and keys[0] != found:
            yield keys.pop(), Group(items)
            items = []
        if not keys:
            keys.append(found)
        items.append(item)
    if keys:
        yield keys.pop(), Group(items)


def groupby__key[T, K](iterable: Iterable[T], key: Callable[[T], K]) -> Iterator[tuple[K, Group[T]]]:
    yield from groupby__2(iterable, key)


def product[T](*iterables: Iterable[T]) -> Generator[tuple[T, ...], None]:
    return products([list(items) for items in iterables])


def products[T](pools: own[list[list[T]]]) -> Iterator[tuple[T, ...]]:
    if not all(pools):
        return
    places = [0] * len(pools)
    while True:
        yield tuple([pool[place] for pool, place in zip(pools, places)])
        at = len(pools) - 1
        while at >= 0 and places[at] == len(pools[at]) - 1:
            places[at] = 0
            at -= 1
        if at < 0:
            return
        places[at] += 1


def product__1[T](first: Iterable[T]) -> Iterator[tuple[T]]:
    for one in list(first):
        yield (one,)


def product__2[T, U](first: Iterable[T], second: Iterable[U]) -> Iterator[tuple[T, U]]:
    ones, twos = list(first), list(second)
    for one in ones:
        for two in twos:
            yield one, two


def product__3[T, U, V](
    first: Iterable[T], second: Iterable[U], third: Iterable[V]
) -> Iterator[tuple[T, U, V]]:
    ones, twos, threes = list(first), list(second), list(third)
    for one in ones:
        for two in twos:
            for three in threes:
                yield one, two, three


def product__repeat[T](*iterables: Iterable[T], repeat: int) -> Generator[tuple[T, ...], None]:
    if repeat < 0:
        raise ValueError("repeat argument cannot be negative")
    return products([list(items) for _ in range(repeat) for items in iterables])


def taken(r: int) -> int:
    if r < 0:
        raise ValueError("r must be non-negative")
    return r


def combinations[T](iterable: Iterable[T], r: int) -> Generator[tuple[T, ...], None]:
    return combined(list(iterable), taken(r))


def combined[T](pool: own[list[T]], r: int) -> Iterator[tuple[T, ...]]:
    places = list(range(r))
    if r > len(pool):
        return
    while True:
        yield tuple([pool[place] for place in places])
        at = r - 1
        while at >= 0 and places[at] == at + len(pool) - r:
            at -= 1
        if at < 0:
            return
        places[at] += 1
        for later in range(at + 1, r):
            places[later] = places[later - 1] + 1


def combinations_with_replacement[T](iterable: Iterable[T], r: int) -> Generator[tuple[T, ...], None]:
    return combined_again(list(iterable), taken(r))


def combined_again[T](pool: own[list[T]], r: int) -> Iterator[tuple[T, ...]]:
    places = [0] * r
    if not pool and r > 0:
        return
    while True:
        yield tuple([pool[place] for place in places])
        at = r - 1
        while at >= 0 and places[at] == len(pool) - 1:
            at -= 1
        if at < 0:
            return
        places[at:] = [places[at] + 1] * (r - at)


def permutations[T](iterable: Iterable[T], r: int | None = None) -> Generator[tuple[T, ...], None]:
    pool = list(iterable)
    size = taken(len(pool) if r is None else r)
    return permuted(pool, size)


def permuted[T](pool: own[list[T]], size: int) -> Iterator[tuple[T, ...]]:
    if size > len(pool):
        return
    places = list(range(len(pool)))
    turns = list(range(len(pool), len(pool) - size, -1))
    while True:
        yield tuple([pool[place] for place in places[:size]])
        at = size - 1
        while at >= 0 and turns[at] == 1:
            places.append(places.pop(at))
            turns[at] = len(pool) - at
            at -= 1
        if at < 0:
            return
        turns[at] -= 1
        other = len(pool) - turns[at]
        places[at], places[other] = places[other], places[at]


def batched[T](iterable: Iterable[T], n: int, *, strict: bool = False) -> Generator[tuple[T, ...], None]:
    if n < 1:
        raise ValueError("n must be at least one")
    return batches(iterable, n, strict)


def batches[T](iterable: Iterable[T], n: int, strict: bool) -> Iterator[tuple[T, ...]]:
    batch: list[T] = []
    for item in iterable:
        batch.append(item)
        if len(batch) == n:
            yield tuple(batch)
            batch = []
    if batch:
        if strict:
            raise ValueError("batched(): incomplete batch")
        yield tuple(batch)


def islice[T](iterable: Iterable[T], stop: int | None) -> Generator[T, None]:
    if stop is not None and stop < 0:
        raise ValueError("Stop argument for islice() must be None or an integer: 0 <= x <= sys.maxsize.")
    return picked(iterable, 0, stop, 1)


def islice__3[T](iterable: Iterable[T], start: int | None, stop: int | None) -> Generator[T, None]:
    return islice__4(iterable, start, stop, 1)


def islice__4[T](
    iterable: Iterable[T], start: int | None, stop: int | None, step: int | None
) -> Generator[T, None]:
    first = 0 if start is None else start
    by = 1 if step is None else step
    if first < 0 or (stop is not None and stop < 0):
        raise ValueError("Indices for islice() must be None or an integer: 0 <= x <= sys.maxsize.")
    if by < 1:
        raise ValueError("Step for islice() must be a positive integer or None.")
    return picked(iterable, first, stop, by)


def picked[T](iterable: Iterable[T], first: int, stop: int | None, step: int) -> Iterator[T]:
    if stop == 0:
        return
    last = None if stop is None else max(first, stop)
    at = 0
    for item in iterable:
        if at >= first and (at - first) % step == 0 and (stop is None or at < stop):
            yield item
        at += 1
        if at == last:
            return


def zip_longest__3[T, U, V](
    first: Iterable[T], second: Iterable[U], third: Iterable[V]
) -> Iterator[tuple[T | None, U | None, V | None]]:
    yield from zip_longest__3_fillvalue(first, second, third, fillvalue=None)


def zip_longest__3_fillvalue[T, U, V, F](
    first: Iterable[T], second: Iterable[U], third: Iterable[V], *, fillvalue: F
) -> Iterator[tuple[T | F, U | F, V | F]]:
    ones = iter(first)
    twos = iter(second)
    threes = iter(third)
    while True:
        is_one, is_two, is_three = ones.step(), twos.step(), threes.step()
        if not (is_one or is_two or is_three):
            return
        one: T | F = ones.given() if is_one else fillvalue
        two: U | F = twos.given() if is_two else fillvalue
        three: V | F = threes.given() if is_three else fillvalue
        yield one, two, three


def zip_longest[T, U](first: Iterable[T], second: Iterable[U]) -> Iterator[tuple[T | None, U | None]]:
    yield from zip_longest__fillvalue(first, second, fillvalue=None)


def zip_longest__fillvalue[T, U, F](
    first: Iterable[T], second: Iterable[U], *, fillvalue: F
) -> Iterator[tuple[T | F, U | F]]:
    ones = iter(first)
    twos = iter(second)
    while True:
        is_one, is_two = ones.step(), twos.step()
        if not (is_one or is_two):
            return
        one: T | F = ones.given() if is_one else fillvalue
        two: U | F = twos.given() if is_two else fillvalue
        yield one, two
