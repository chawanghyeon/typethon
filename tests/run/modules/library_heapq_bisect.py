from bisect import bisect, bisect_left, bisect_right, insort, insort_left
from heapq import heapify, heappop, heappush, heappushpop, heapreplace, nlargest, nsmallest


def main() -> None:
    heap: list[int] = []
    for n in [5, 3, 8, 1, 9, 2, 7]:
        heappush(heap, n)
    print(heap)
    out: list[int] = []
    while heap:
        out.append(heappop(heap))
    print(out)
    data = [9, 4, 7, 1, 8, 2, 6]
    heapify(data)
    print(data)
    print(heappushpop(data, 0), heappushpop(data, 5))
    print(heapreplace(data, 3))
    print(data)
    print(nsmallest(3, [9, 4, 7, 1, 8]), nlargest(2, [9, 4, 7, 1, 8]), nsmallest(0, [1]), nlargest(9, [2, 1]))
    try:
        heappop(heap)
    except IndexError as e:
        print(e)
    ordered = [1, 3, 3, 5, 8]
    print(bisect_left(ordered, 3), bisect_right(ordered, 3), bisect(ordered, 4), bisect(ordered, 9, 1, 3))
    print(bisect_left(ordered, 0), bisect_right(ordered, 100), bisect_left(ordered, 5, 1))
    insort(ordered, 4)
    insort_left(ordered, 3)
    print(ordered)
    try:
        bisect_left(ordered, 1, -1)
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()
