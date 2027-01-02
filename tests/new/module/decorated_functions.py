import functools
from collections.abc import Callable
from typing import ParamSpec, Self, TypeVar

from typethon import inout, own

P = ParamSpec("P")
R = TypeVar("R")


def timed(func: own[Callable[P, R]]) -> Callable[P, R]:
    calls = 0

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        nonlocal calls
        calls += 1
        print("enter", func.__name__, calls)
        return func(*args, **kwargs)

    return wrapper


@timed
def add(a: int, b: int = 2, *, scale: int = 1) -> int:
    return (a + b) * scale


class Account:
    def __init__(self, n: int) -> None:
        self.n: int = n

    @timed
    def deposit(self: inout[Self], amount: int = 3) -> int:
        self.n += amount
        return self.n
