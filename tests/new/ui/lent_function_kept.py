from collections.abc import Callable
from typing import Self

from typethon import inout, own


class Keeper:
    def __init__(self) -> None:
        self.f: Callable[[int], int] = lambda x: x

    def keep(self: inout[Self], f: Callable[[int], int]) -> None:
        self.f = f


def given(f: Callable[[int], int]) -> Callable[[int], int]:
    return f


def listed(f: Callable[[int], int]) -> list[Callable[[int], int]]:
    g = f
    return [f, g]


def wrapped(f: Callable[[int], int]) -> Callable[[int], int]:
    return lambda x: f(x) + 1


def maybe(f: own[Callable[[int], int] | None] = None) -> Callable[[int], int] | None:
    return f


def picked(f: Callable[[int], int], is_it: bool) -> Callable[[int], int]:
    return f if is_it else lambda x: x


def handed(f: Callable[[int], int]) -> Callable[[int], int] | None:
    return maybe(f)


def main() -> None:
    k = Keeper()
    for i in range(2):
        xs = [i]
        k.keep(lambda x: xs[0] + x)
        h = given(lambda x: xs[0] + x)
        j = listed(lambda x: xs[0] + x)
        m = maybe(lambda x: i + x)
        print(k.f(1), h(1), j[0](1), wrapped(lambda x: xs[0] + x)(2), m is None)
        print(picked(lambda x: xs[0] + x, True)(5), handed(lambda x: xs[0] + x) is None)


if __name__ == "__main__":
    main()
