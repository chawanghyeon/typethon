from collections.abc import Callable
from typing import Self

from typethon import inout


class Desk:
    def __init__(self) -> None:
        self.step: Callable[[int], int] = lambda n: n + 1
        self.used: int = 0

    def renewed(self: inout[Self]) -> int:
        self.used += 1
        self.step = lambda n: n * 100
        return self.used

    def work(self: inout[Self]) -> int:
        return self.step(self.renewed()) + self.step(1)


def noted(text: str) -> str:
    print("noted", text)
    return str(text)


def adder(more: int) -> Callable[[int], int]:
    print("adder", more)
    return lambda n: n + more


def given(n: int) -> int:
    print("given", n)
    return n


def captured() -> None:
    n = 0
    word = "a"
    rows = [1]

    def bump() -> int:
        nonlocal n, word, rows
        n += 1
        word += "b"
        rows = [*rows, n]
        return n

    def shown(made: int) -> str:
        return f"{made} {n} {word} {rows}"

    def added(made: int) -> int:
        nonlocal n
        n += made
        return n

    print(shown(bump()), shown(bump() + bump()))
    print(added(bump()), added(added(1)))
    print(shown(n := 50))


def main() -> None:
    table = {"one": adder(1), "two": adder(2)}
    print(table[noted("one")](given(5)))
    print(adder(3)(given(6)))
    print(Desk().work())
    captured()


if __name__ == "__main__":
    main()
