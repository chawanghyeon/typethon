from collections.abc import Callable


def adder(n: int) -> Callable[[int], int]:
    def add(x: int) -> int:
        return x + n

    return add


def apply(f: Callable[[int], int], x: int) -> int:
    return f(x)


def registered(hooks: Callable[[Callable[[int], int]], None]) -> None:
    hooks(adder(1))
