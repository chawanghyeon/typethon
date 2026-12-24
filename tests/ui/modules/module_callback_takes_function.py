from collections.abc import Callable


def registered(hook: Callable[[Callable[[int], int]], int]) -> int:
    return hook(lambda n: n + 1)
