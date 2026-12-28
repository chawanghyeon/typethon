import heapq
import zlib
from collections import deque
from functools import reduce
from itertools import (
    accumulate,
    combinations,
    combinations_with_replacement,
    compress,
    count,
    groupby,
    permutations,
    repeat,
)


def larger(a: int, b: int) -> int:
    return max(b, a)


def main() -> None:
    print(list(repeat(object="ab", times=2)), next(repeat(object=3)))
    print(list(combinations(iterable=[1, 2, 3], r=2)))
    print(list(combinations_with_replacement(iterable=["a", "b"], r=2)))
    print(list(permutations(iterable=["x", "y"], r=1)), list(permutations(iterable=[1, 2])))
    print(list(accumulate(iterable=[3, 1, 4], func=larger)), list(accumulate(iterable=[3, 1, 4])))
    print(list(compress(data=[1, 2, 3], selectors=[True, False, True])), next(count(start=4, step=2)))
    for key, group in groupby(iterable=["ant", "ape", "bee"], key=lambda word: word[0]):
        print(key, list(group))
    for number, same in groupby(iterable=[1, 1, 2]):
        print(number, list(same))
    heap = [4, 8]
    heapq.heappush(heap, 1)
    print(heapq.heappushpop(heap, 0), heapq.nsmallest(n=2, iterable=heap))
    line = deque([1, 2, 3])
    line.append(4)
    line.rotate(1)
    print(line, reduce(larger, [2, 5, 3]), zlib.decompress(zlib.compress(b"abc", level=9), wbits=15))


if __name__ == "__main__":
    main()
