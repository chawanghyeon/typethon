from collections.abc import Callable

import tinypkg


def lent(f: Callable[[int], int]) -> int:
    n: int = tinypkg.apply(f, 1)
    return n


def short() -> int:
    n: int = tinypkg.apply(lambda x: x + 1, 1)
    return n


class Box:
    def __init__(self, n: int) -> None:
        self.n: int = n

    def plus(self, k: int) -> int:
        return self.n + k


def bound() -> int:
    box = Box(1)
    n: int = tinypkg.apply(box.plus, 2)
    return n
