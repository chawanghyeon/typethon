import heapq
import operator
import unicodedata
import zlib
from collections import deque
from functools import reduce
from itertools import chain, takewhile


def main() -> None:
    heap = [4, 8]
    heapq.heappush(heap=heap, item=1)
    print(heapq.heappushpop(heap, item=0))
    print(list(takewhile(predicate=lambda n: n < 3, xs=[1, 5])))
    print(list(chain(first=[1], second=[2])))
    print(reduce(function=operator.add, xs=[1, 2]))
    print(operator.add(a=1, b=2), unicodedata.category(character="a"), zlib.crc32(b"a", value=1))
    line = deque([1])
    line.append(x=2)
    print(heap, line)


if __name__ == "__main__":
    main()
