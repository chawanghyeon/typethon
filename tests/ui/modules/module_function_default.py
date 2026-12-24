from collections.abc import Callable


def twice(n: int) -> int:
    return n * 2


def use(f: Callable[[int], int] = twice) -> int:
    return f(1)
