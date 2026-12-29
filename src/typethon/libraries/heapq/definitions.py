from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Iterator
from typing import TypeVar

from typethon import inout, own

T = TypeVar("T")
K = TypeVar("K")


def siftdown(heap: inout[list[T]], startpos: int, position: int) -> None:
    pos = position
    while pos > startpos:
        parentpos = (pos - 1) >> 1
        if not (heap[pos] < heap[parentpos]):
            break
        heap[pos], heap[parentpos] = heap[parentpos], heap[pos]
        pos = parentpos


def siftup(heap: inout[list[T]], position: int) -> None:
    endpos = len(heap)
    pos = position
    childpos = 2 * pos + 1
    while childpos < endpos:
        rightpos = childpos + 1
        if rightpos < endpos and not (heap[childpos] < heap[rightpos]):
            childpos = rightpos
        heap[pos], heap[childpos] = heap[childpos], heap[pos]
        pos = childpos
        childpos = 2 * pos + 1
    siftdown(heap, position, pos)


def heappush(heap: inout[list[T]], item: own[T], /) -> None:
    heap.append(item)
    siftdown(heap, 0, len(heap) - 1)


def heappop(heap: inout[list[T]], /) -> T:
    if len(heap) == 0:
        raise IndexError("index out of range")
    last = len(heap) - 1
    heap[0], heap[last] = heap[last], heap[0]
    smallest = heap.pop()
    if len(heap) > 0:
        siftup(heap, 0)
    return smallest


def heapreplace(heap: inout[list[T]], item: own[T], /) -> T:
    if len(heap) == 0:
        raise IndexError("index out of range")
    heap.append(item)
    last = len(heap) - 1
    heap[0], heap[last] = heap[last], heap[0]
    smallest = heap.pop()
    siftup(heap, 0)
    return smallest


def heappushpop(heap: inout[list[T]], item: own[T], /) -> T:
    if len(heap) > 0 and heap[0] < item:
        item, heap[0] = heap[0], item
        siftup(heap, 0)
    return item


def heapify(x: inout[list[T]], /) -> None:
    for i in reversed(range(len(x) // 2)):
        siftup(x, i)


def nsmallest(n: int, iterable: Iterable[T]) -> list[T]:
    return sorted(iterable)[: max(n, 0)]


def nlargest(n: int, iterable: Iterable[T]) -> list[T]:
    return sorted(iterable, reverse=True)[: max(n, 0)]


def nsmallest_key(n: int, iterable: Iterable[T], key: Callable[[T], K]) -> list[T]:
    return sorted(iterable, key=key)[: max(n, 0)]


def nlargest_key(n: int, iterable: Iterable[T], key: Callable[[T], K]) -> list[T]:
    return sorted(iterable, key=key, reverse=True)[: max(n, 0)]


def merge(first: Collection[T], second: Collection[T], /) -> Iterator[T]:
    i = 0
    j = 0
    while i < len(first) and j < len(second):
        if second[j] < first[i]:
            yield second[j]
            j += 1
        else:
            yield first[i]
            i += 1
    while i < len(first):
        yield first[i]
        i += 1
    while j < len(second):
        yield second[j]
        j += 1


__all__ = ["heapify", "heappop", "heappush", "heappushpop", "heapreplace", "merge", "nlargest", "nsmallest"]
