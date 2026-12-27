import copy
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import TypeVar

from typethon import borrow, own

T = TypeVar("T")
K = TypeVar("K")
V = TypeVar("V")


@dataclass
class Point:
    x: int
    y: int


def first(xs: list[T]) -> borrow[T]:
    return xs[0]


def count(xs: list[T], target: T) -> int:
    n = 0
    for x in xs:
        if x == target:
            n += 1
    return n


def pair(a: own[T], b: own[T]) -> tuple[T, T]:
    return a, b


def mapped(f: Callable[[T], V], xs: list[T]) -> list[V]:
    return [f(x) for x in xs]


def keys_of(d: dict[K, V]) -> list[K]:
    return copy.deepcopy([k for k in d])


def largest(xs: Sequence[int]) -> int:
    best = xs[0]
    for x in xs[1:]:
        if x > best:
            best = x
    return best


def total(xs: Iterable[int]) -> int:
    return sum(xs)


def size(xs: Iterable[T]) -> int:
    n = 0
    for _ in xs:
        n += 1
    return n


def joined(words: Iterable[str]) -> str:
    return "-".join(sorted(words))


def lookup(table: Mapping[str, int], key: str) -> int:
    return table.get(key, -1)


def last(xs: Sequence[T]) -> borrow[T]:
    return xs[len(xs) - 1]


def describe(xs: list[T]) -> str:
    return f"{len(xs)} items: {xs}"


def nested(xs: list[T]) -> int:
    return count(xs, first(xs)) + len(pair(len(xs), 0))


def double(n: int) -> int:
    return n * 2


def main() -> None:
    print(first([3, 4]), first(["a", "b"]), first([1.5]))
    print(count([1, 2, 1], 1), count(["x", "y"], "y"))
    print(pair(1, 2), pair("a", "b"))
    suffix = "!"

    def shout(s: str) -> str:
        return s + suffix

    print(mapped(double, [1, 2, 3]), mapped(shout, ["a", "b"]), mapped(lambda s: len(s) * 2, ["abc"]))
    print(keys_of({"a": 1, "b": 2}), keys_of({3: "c"}))
    print(largest([3, 9, 2]), largest((5, 1, 7)))
    print(total([1, 2, 3]), total({4, 5}), total((6, 7)))
    print(joined(["b", "a"]), joined({"z"}), size({8: "h"}), size("cab"), size([[1]]))
    print(lookup({"a": 1}, "a"), lookup({"a": 1}, "b"))
    print(last([1, 2, 3]), last(("p", "q")))
    print(describe([1, 2]), describe(["s"]), describe([[1], [2, 3]]))
    print(nested([5, 5, 6]), nested(["k"]))
    points = [Point(1, 2), Point(3, 4)]
    print(count(points, Point(1, 2)), describe(points))


if __name__ == "__main__":
    main()
