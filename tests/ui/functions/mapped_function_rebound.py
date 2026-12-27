from collections.abc import Callable
from typing import Self

from typethon import inout, own


def up(n: int) -> int:
    return n + 1


def down(n: int) -> int:
    return n - 1


def odd(n: int) -> bool:
    return n % 2 == 1


class Scale:
    def __init__(self, by: int) -> None:
        self.by: int = by

    def of(self, n: int) -> int:
        return n * self.by


def mapped(xs: list[int]) -> None:
    step: Callable[[int], int] = up
    for y in map(step, xs):
        print(y)
        step = down


def picked(xs: list[int]) -> None:
    test: Callable[[int], bool] = odd
    for y in filter(test, xs):
        print(y)
        test = lambda n: n > 2


def method(xs: list[int]) -> None:
    scale = Scale(2)
    for y in map(scale.of, xs):
        print(y)
        scale = Scale(3)


class Held:
    def __init__(self) -> None:
        self.scale: Scale = Scale(2)

    def run(self: inout[Self], xs: list[int]) -> None:
        for y in map(self.scale.of, xs):
            print(y)
            self.scale = Scale(3)

    def changed(self: inout[Self], xs: list[int]) -> None:
        for y in map(self.scale.of, xs):
            self.scale.by = y


class Source:
    def __init__(self, lines: own[list[str]]) -> None:
        self.lines: list[str] = lines

    def take(self: inout[Self]) -> str:
        return self.lines.pop() if self.lines else ""


class Shop:
    def __init__(self) -> None:
        self.scales: list[Scale] = [Scale(2), Scale(3)]
        self.source: Source = Source(["b", "include", "a"])

    def drain(self: inout[Self]) -> None:
        for line in iter(self.source.take, ""):
            if line == "include":
                self.source = Source(["inner"])

    def replaced(self: inout[Self], xs: list[int], at: int) -> None:
        for x in map(self.scales[0].of, xs):
            self.scales[at] = Scale(x)


def read_late(xs: list[int]) -> None:
    by = 2
    for y in map(lambda n: n * by, xs):
        print(y)
        by = 3


def main() -> None:
    mapped([1, 2])
    picked([1, 2])
    method([1, 2])
    held = Held()
    held.run([1, 2])
    shop = Shop()
    shop.drain()
    shop.replaced([1], 0)
    held.changed([1])
    read_late([1, 2])


if __name__ == "__main__":
    main()
