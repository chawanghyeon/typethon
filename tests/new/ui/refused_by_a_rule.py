from dataclasses import astuple, dataclass
from typing import TypedDict

from typethon import borrow, inout, own

Movie = TypedDict("Movie", {"name": str})


class Money:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def __iadd__(self, k: int) -> "Money":
        return Money(self.n + k)


class Coin:
    def __init__(self, n: int) -> None:
        self.n: int = n


@dataclass
class Bag:
    coins: list[Coin]


def kept(row: own[list[int]]) -> list[int]:
    return row


def lent(row: borrow[list[int]]) -> int:
    return len(row)


def made(n: int) -> inout[list[int]]:
    return [n]


def rough(loud: bool) -> float:
    if loud:
        from math import sqrt
    return 1.0


def shadowed() -> int:
    total = 1

    def step(n: int) -> int:
        return n + total

    def wrap(total: int) -> int:
        return step(total)

    return wrap(2)


def main() -> None:
    k = 2
    print(sorted([3, 1], key=k), kept(own([1])), "\ud800")
    money = Money(1)
    money += 2
    mixed = (1, "a")
    for i in range(2):
        print(mixed[i])
    print(astuple(Bag([Coin(1)])))


if __name__ == "__main__":
    main()
