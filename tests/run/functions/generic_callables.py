from collections.abc import Callable
from typing import Self, TypeVar

from typethon import inout, own

T = TypeVar("T")
R = TypeVar("R")


class Pack:
    def __init__(self, data: str) -> None:
        self.data: str = data
        self.at: int = 0

    def some(self: inout[Self], n: int, read: Callable[[str, int], tuple[T, int]]) -> list[T]:
        found = []
        for _ in range(n):
            item, self.at = read(self.data, self.at)
            found.append(item)
        return found

    def three(self: inout[Self], read: Callable[[str, int], tuple[T, int]]) -> list[T]:
        return self.some(3, read)


def digit(data: str, at: int) -> tuple[int, int]:
    return int(data[at]), at + 1


def pair(data: str, at: int) -> tuple[str, int]:
    return data[at : at + 2], at + 2


def sift(heap: inout[list[T]], at: int, less: Callable[[T, T], bool]) -> None:
    while at > 0:
        parent = (at - 1) // 2
        if not less(heap[at], heap[parent]):
            return
        heap[at], heap[parent] = heap[parent], heap[at]
        at = parent


def push(heap: inout[list[T]], item: own[T], less: Callable[[T, T], bool]) -> None:
    heap.append(item)
    sift(heap, len(heap) - 1, less)


def int_less(a: int, b: int) -> bool:
    return a < b


def text_less(a: str, b: str) -> bool:
    return a < b


def total(xs: list[T], key: Callable[[T], float]) -> float:
    found = 0.0
    for x in xs:
        found += key(x)
    return found


def handed(xs: list[T], key: Callable[[T], float]) -> float:
    return total(xs, key)


def half(n: int) -> float:
    return n / 2


def mapped(f: Callable[[T], R], xs: list[T]) -> list[R]:
    return [f(x) for x in xs]


def passed(f: Callable[[T], R], xs: list[T]) -> list[R]:
    return mapped(f, xs)


def chosen(xs: list[T], keep: Callable[[T], bool] | None = None) -> int:
    if keep is None:
        return len(xs)
    return len([1 for x in xs if keep(x)])


def main() -> None:
    heap: list[int] = []
    for n in [5, 3, 8, 1]:
        push(heap, n, int_less)
    print(heap)
    words = ["pear", "fig"]
    push(words, "apple", text_less)
    print(words)
    print(total([1, 2, 3], half), handed([1, 2, 4], half))
    print(total(["a", "bcd"], lambda s: len(s) * 1.5))
    print(passed(half, [3, 4]), passed(lambda n: f"<{n}>", [1]))
    print(mapped(len, ["a", "bc"]), mapped(str.upper, ["x", "yz"]), mapped(str, [1, 2]))
    base = 10

    def shifted(n: int) -> int:
        return n + base

    print(passed(shifted, [1, 2]))
    print(chosen([1, 2, 3]), chosen([1, 2, 3], lambda n: n > 1), chosen(["a", ""], lambda s: s != ""))
    pack = Pack("123abcdef")
    print(pack.three(digit), pack.three(pair))


if __name__ == "__main__":
    main()
