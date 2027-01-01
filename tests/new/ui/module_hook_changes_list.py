from collections.abc import Callable

from typethon import own

HOOKS: list[Callable[[int], int]] = []


def hook(f: own[Callable[[int], int]]) -> None:
    global HOOKS
    HOOKS.append(f)


def run(n: int) -> int:
    for f in HOOKS:
        n = f(n)
    return n
