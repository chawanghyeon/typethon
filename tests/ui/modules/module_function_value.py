from collections.abc import Callable


def apply(f: Callable[[int], int], x: int) -> int:
    return f(x)


def doubled(xs: list[int]) -> list[int]:
    factor = 2

    def scale(n: int) -> int:
        return n * factor

    return [apply(scale, x) for x in xs]
