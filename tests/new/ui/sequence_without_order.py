import random
from bisect import bisect_left
from collections import deque
from collections.abc import Sequence


def last(items: Sequence[int]) -> int:
    return items[len(items) - 1]


def told(table: dict[str, int]) -> None:
    print(last({1, 2}), last(table.values()), last(reversed([1])), last({1: 2}))
    print(last(range(4)), last((1, 2)), last([3]), last(sorted({1, 2})))
    print(random.choice(table), random.choice(deque([1, 2])), bisect_left({1, 2}, 1))


def main() -> None:
    told({"a": 1})


if __name__ == "__main__":
    main()
