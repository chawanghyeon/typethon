from collections import Counter, deque
from collections.abc import Iterator
from heapq import merge, nlargest
from itertools import accumulate, chain, combinations, islice, pairwise, permutations, product
from statistics import fmean, stdev


def queued(s: set[int]) -> None:
    print(deque(s))


def queued_keys(d: dict[str, int]) -> None:
    print(deque(d), deque(d.values()))


def largest(s: set[int]) -> None:
    print(nlargest(2, s))


def picked(s: set[int], d: dict[str, int]) -> None:
    print(list(combinations(s, 2)), list(permutations(d, 2)))


def joined(s: set[int], d: dict[str, int]) -> None:
    print(list(product(s, d)), list(chain(s, [1])))


def summed(d: dict[str, int]) -> None:
    print(list(accumulate(d.values())), list(pairwise(d)), list(islice(d, 1)))


def texts(s: str) -> None:
    print(deque(s), Counter(s), list(combinations(s, 2)))


def made(d: dict[str, int]) -> None:
    print(deque(x + 1 for x in d.values()), deque(range(3)), deque("ab"), deque((1, 2)))


def numbers(count: int) -> Iterator[int]:
    yield from range(count)


def counted(s: set[int], d: dict[str, int], t: tuple[int, ...]) -> None:
    print(fmean(s), fmean(d.values()), stdev(t), fmean(x * 2 for x in t), deque(t), deque(numbers(3), maxlen=2))
    print(list(merge({1, 5}, (2, 3))), list(combinations(numbers(3), 2)), fmean([1, 2]), fmean([True, False]))


def main() -> None:
    s = {1, 2, 3}
    d = {"a": 1, "b": 2}
    queued(s)
    counted(s, d, (4, 6, 8))
    queued_keys(d)
    picked(s, d)
    joined(s, d)
    summed(d)
    texts("abc")
    made(d)


if __name__ == "__main__":
    main()
