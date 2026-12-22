from __future__ import annotations

from collections.abc import Iterable

from typethon import inout


def siftdown(heap: inout[list[int]], startpos: int, position: int) -> None:
    newitem = heap[position]
    pos = position
    while pos > startpos:
        parentpos = (pos - 1) >> 1
        parent = heap[parentpos]
        if newitem >= parent:
            break
        heap[pos] = parent
        pos = parentpos
    heap[pos] = newitem


def siftup(heap: inout[list[int]], position: int) -> None:
    endpos = len(heap)
    newitem = heap[position]
    pos = position
    childpos = 2 * pos + 1
    while childpos < endpos:
        rightpos = childpos + 1
        if rightpos < endpos and heap[childpos] >= heap[rightpos]:
            childpos = rightpos
        heap[pos] = heap[childpos]
        pos = childpos
        childpos = 2 * pos + 1
    heap[pos] = newitem
    siftdown(heap, position, pos)


def heappush(heap: inout[list[int]], item: int) -> None:
    heap.append(item)
    last = len(heap) - 1
    siftdown(heap, 0, last)


def heappop(heap: inout[list[int]]) -> int:
    if len(heap) == 0:
        raise IndexError("index out of range")
    last = heap.pop()
    if len(heap) == 0:
        return last
    smallest = heap[0]
    heap[0] = last
    siftup(heap, 0)
    return smallest


def heapreplace(heap: inout[list[int]], item: int) -> int:
    if len(heap) == 0:
        raise IndexError("index out of range")
    smallest = heap[0]
    heap[0] = item
    siftup(heap, 0)
    return smallest


def heappushpop(heap: inout[list[int]], item: int) -> int:
    if len(heap) == 0 or item <= heap[0]:
        return item
    smallest = heap[0]
    heap[0] = item
    siftup(heap, 0)
    return smallest


def heapify(x: inout[list[int]]) -> None:
    for i in reversed(range(len(x) // 2)):
        siftup(x, i)


def nsmallest(n: int, iterable: Iterable[int]) -> list[int]:
    return sorted(iterable)[: max(n, 0)]


def nlargest(n: int, iterable: Iterable[int]) -> list[int]:
    return sorted(iterable, reverse=True)[: max(n, 0)]


__all__ = ["heapify", "heappop", "heappush", "heappushpop", "heapreplace", "nlargest", "nsmallest"]
