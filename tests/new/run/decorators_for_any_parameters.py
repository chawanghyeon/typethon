import asyncio
import functools
from collections.abc import Awaitable, Callable
from typing import Concatenate, ParamSpec, Self, TypeVar

from typethon import inout, own

P = ParamSpec("P")
Q = ParamSpec("Q")
T = TypeVar("T")
R = TypeVar("R")


def timed(func: own[Callable[P, R]]) -> Callable[P, R]:
    calls = 0

    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        nonlocal calls
        calls += 1
        print("enter", func.__name__, calls)
        result = func(*args, **kwargs)
        print("leave", func.__qualname__)
        return result

    return wrapper


def retry(times: int) -> Callable[[own[Callable[Q, T]]], Callable[Q, T]]:
    def deco(func: own[Callable[Q, T]]) -> Callable[Q, T]:
        def wrapper(*args: Q.args, **kwargs: Q.kwargs) -> T:
            for at in range(times):
                try:
                    return func(*args, **kwargs)
                except ValueError as e:
                    print("again", at, e)
            return func(*args, **kwargs)

        return wrapper

    return deco


def later(func: own[Callable[P, Awaitable[R]]]) -> Callable[P, Awaitable[R]]:
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("await", func.__name__)
        return await func(*args, **kwargs)

    return wrapper


def counted(func: own[Callable[P, int]]) -> Callable[P, str]:
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> str:
        return f"<{func(*args, **kwargs)}>"

    return wrapper


def with_name(func: own[Callable[Concatenate[str, P], R]]) -> Callable[P, R]:
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return func("me", *args, **kwargs)

    return wrapper


SEEN: list[str] = []


@timed
def add(a: int, b: int = 2, *more: int, scale: int = 1) -> int:
    """Adds."""
    return (a + b + sum(more)) * scale


@retry(2)
@timed
def shaky(text: str) -> int:
    return int(text)


@later
async def fetch(key: str, n: int = 2) -> str:
    await asyncio.sleep(0)
    return key * n


@counted
def size(text: str) -> int:
    return len(text)


@with_name
def greet(name: str, word: str = "hi") -> None:
    print(word, name)


@timed
def push_(items: inout[list[int]], n: int) -> None:
    items.append(n)


class Account:
    def __init__(self, n: int) -> None:
        self.n: int = n

    @timed
    def deposit(self: inout[Self], amount: int = 3) -> int:
        self.n += amount
        return self.n

    @property
    @timed
    def shown(self) -> str:
        return f"[{self.n}]"

    @staticmethod
    @timed
    def zero() -> int:
        return 0


def main() -> None:
    print(add(1), add(1, 5, 6, 7, scale=2), add(b=1, a=1))
    print(shaky("12"))
    try:
        shaky("x")
    except ValueError as e:
        print("gave up", e)
    print(asyncio.run(fetch("ab")), size("four"))
    greet()
    greet(word="yo")
    xs = [1]
    push_(xs, 2)
    print(xs)
    a = Account(1)
    print(a.deposit(), a.deposit(amount=10), a.shown, Account.zero())


if __name__ == "__main__":
    main()
