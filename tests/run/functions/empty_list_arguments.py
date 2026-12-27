import copy
from collections.abc import Iterable, Sequence
from typing import TypeVar

from typethon import own


def f(xs: Iterable[str]) -> int:
    return len(list(xs))


def g(xs: Sequence[str]) -> int:
    return len(xs)


def h(xs: Iterable[int | None]) -> int:
    return sum(1 for x in xs if x is None)


T = TypeVar("T")


def k(xs: Sequence[T], x: own[T]) -> list[T]:
    return [*copy.deepcopy(xs), x]


def main() -> None:
    print(g([]))
    print(f([]), f(["a"]), h([]), h([1, None]), k([], 1), k([2.5], 3.0))


if __name__ == "__main__":
    main()
