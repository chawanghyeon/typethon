from collections.abc import Callable

import tinypkg
from typethon import own

COUNTS: list[int] = []


def double(n: int) -> int:
    return n * 2


def lost(n: int = 0) -> None:
    raise ValueError(f"lost {n}")


def noted(n: int) -> None:
    global COUNTS
    COUNTS.append(n)


def _adder(n: int) -> Callable[[int], int]:
    return lambda m: m + n


def _counter() -> Callable[[], int]:
    n = 0

    def up() -> int:
        nonlocal n
        n += 1
        return n

    return up


def main() -> None:
    a: int = tinypkg.twice(double, 3)
    b: int = tinypkg.in_a_thread(double, 21)
    print(a, b, tinypkg.apply(lambda x: x + 1, 4), tinypkg.apply(len, [1, 2]))
    words = ["a", "b"]
    print(tinypkg.apply(lambda: words.copy()))
    print(tinypkg.caught(lost))
    try:
        tinypkg.apply(lost, 7)
    except ValueError as err:
        print("caught", err)
    tinypkg.SIGNAL.connect(noted)
    tinypkg.SIGNAL.send(5)
    print(COUNTS)
    add, up = _adder(10), _counter()
    g: int = tinypkg.apply(add, 5)
    tinypkg.apply(up)
    h: int = tinypkg.in_a_thread(up)
    print(g, h, up())
