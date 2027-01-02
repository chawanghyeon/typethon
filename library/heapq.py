from collections.abc import Callable, Iterable, Iterator

from typethon import inout, own

__all__ = ["heapify", "heappop", "heappush", "heappushpop", "heapreplace", "merge", "nlargest", "nsmallest"]


def rise[T](heap: inout[list[T]], start: int, at: int) -> None:
    while at > start:
        above = (at - 1) >> 1
        if not heap[at] < heap[above]:
            return
        heap[at], heap[above] = heap[above], heap[at]
        at = above


def settle[T](heap: inout[list[T]], start: int) -> None:
    at = start
    below = 2 * at + 1
    while below < len(heap):
        if below + 1 < len(heap) and not heap[below] < heap[below + 1]:
            below += 1
        heap[at], heap[below] = heap[below], heap[at]
        at = below
        below = 2 * at + 1
    rise(heap, start, at)


def heappush[T](heap: inout[list[T]], item: own[T], /) -> None:
    heap.append(item)
    rise(heap, 0, len(heap) - 1)


def heappop[T](heap: inout[list[T]], /) -> T:
    if not heap:
        raise IndexError("index out of range")
    last = len(heap) - 1
    heap[0], heap[last] = heap[last], heap[0]
    smallest = heap.pop()
    if heap:
        settle(heap, 0)
    return smallest


def heapreplace[T](heap: inout[list[T]], item: own[T], /) -> T:
    if not heap:
        raise IndexError("index out of range")
    item, heap[0] = heap[0], item
    settle(heap, 0)
    return item


def heappushpop[T](heap: inout[list[T]], item: own[T], /) -> T:
    if heap and heap[0] < item:
        item, heap[0] = heap[0], item
        settle(heap, 0)
    return item


def heapify[T](x: inout[list[T]], /) -> None:
    for at in range(len(x) // 2 - 1, -1, -1):
        settle(x, at)


def nsmallest[T](n: int, iterable: Iterable[T]) -> list[T]:
    return sorted(iterable)[: max(n, 0)]


def nsmallest__3[T, K](n: int, iterable: Iterable[T], key: Callable[[T], K]) -> list[T]:
    return sorted(iterable, key=key)[: max(n, 0)]


def nsmallest__key[T, K](n: int, iterable: Iterable[T], *, key: Callable[[T], K]) -> list[T]:
    return sorted(iterable, key=key)[: max(n, 0)]


def nlargest[T](n: int, iterable: Iterable[T]) -> list[T]:
    return sorted(iterable, reverse=True)[: max(n, 0)]


def nlargest__3[T, K](n: int, iterable: Iterable[T], key: Callable[[T], K]) -> list[T]:
    return sorted(iterable, key=key, reverse=True)[: max(n, 0)]


def nlargest__key[T, K](n: int, iterable: Iterable[T], *, key: Callable[[T], K]) -> list[T]:
    return sorted(iterable, key=key, reverse=True)[: max(n, 0)]


def merge[T](*iterables: Iterable[T], reverse: bool = False) -> Iterator[T]:
    yield from sorted([item for items in iterables for item in items], reverse=reverse)


def merge__key[T, K](*iterables: Iterable[T], key: Callable[[T], K], reverse: bool = False) -> Iterator[T]:
    yield from sorted([item for items in iterables for item in items], key=key, reverse=reverse)


def merge__2[T](first: Iterable[T], second: Iterable[T]) -> Iterator[T]:
    ones = iter(first)
    twos = iter(second)
    is_one, is_two = ones.step(), twos.step()
    if is_one and is_two:
        one, two = ones.given(), twos.given()
        while True:
            if two < one:
                yield two
                if not twos.step():
                    yield one
                    break
                two = twos.given()
            else:
                yield one
                if not ones.step():
                    yield two
                    break
                one = ones.given()
    elif is_one:
        yield ones.given()
    elif is_two:
        yield twos.given()
    yield from ones
    yield from twos
