import itertools
from collections.abc import Iterator
from itertools import count
from typing import Self

from typethon import inout

_ids = itertools.count(1)
ODD = count(1, 2)


class A:
    def __init__(self) -> None:
        self._ids: itertools.count = itertools.count(1)
        self._other: Iterator[int] = count()

    def call(self: inout[Self]) -> int:
        n = next(self._ids)
        return n + next(self._other)


class B:
    made = itertools.count(10)

    def __init__(self) -> None:
        self.n: int = next(B.made)


def fresh() -> int:
    global _ids
    return next(_ids)


def local() -> list[tuple[int, str]]:
    ids = itertools.count(5)
    return list(zip(ids, ["a", "b"], strict=False))


def walk() -> list[int]:
    global ODD
    out: list[int] = []
    for n in ODD:
        if n > 6:
            break
        out.append(n)
    return out


def main() -> None:
    a = A()
    print(a.call(), a.call(), fresh(), fresh(), local(), walk())
    print(B().n, B().n, a._ids, ODD)


if __name__ == "__main__":
    main()
