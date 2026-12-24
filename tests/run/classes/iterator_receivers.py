from collections.abc import Iterator
from typing import Self

from typethon import inout, own


class Words:
    def __init__(self, words: own[list[str]]) -> None:
        self.words: list[str] = words
        self.at: int = 0

    def __iter__(self: inout[Self]) -> Self:
        self.at = 0
        return self

    def __next__(self: inout[Self]) -> str:
        if self.at == len(self.words):
            raise StopIteration
        self.at += 1
        return self.words[self.at - 1]


class Pairs:
    def __init__(self) -> None:
        self.n: int = 0

    def __iter__(self) -> Iterator[tuple[int, str]]:
        return self

    def __next__(self: inout[Self]) -> tuple[int, str]:
        if self.n == 2:
            raise StopIteration()
        self.n += 1
        return self.n, "x" * self.n


class Broken:
    def __init__(self) -> None:
        self.n: int = 0

    def __iter__(self) -> "Broken":
        return self

    def __next__(self: inout[Self]) -> int:
        self.n += 1
        if self.n == 3:
            raise ValueError("broke at 3")
        return self.n


class Holder:
    def __init__(self) -> None:
        self.pairs: Pairs = Pairs()

    def drain(self: inout[Self]) -> int:
        total = 0
        for n, _ in self.pairs:
            total += n
        return total


def first_two(words: inout[Words]) -> str:
    return next(words) + next(words, "-")


def main() -> None:
    words = Words(["a", "b", "c"])
    print(first_two(words), next(words, "none"), next(words, "none"))
    print(list(words), "+".join(words))
    for n, text in Pairs():
        print(n, text)
    holder = Holder()
    print(holder.drain(), holder.drain())
    try:
        for x in Broken():
            print(x)
    except ValueError as e:
        print("failed", e)
    broken = Broken()
    try:
        print(list(broken))
    except ValueError as e:
        print("failed", e, broken.n)
    print(next(broken))


if __name__ == "__main__":
    main()
