import asyncio
import functools
from collections.abc import Callable
from dataclasses import dataclass
from typing import ParamSpec, Self, TypeVar

from typethon import inout

P = ParamSpec("P")
R = TypeVar("R")


def traced(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("enter", func.__name__)  # type: ignore
        result = func(*args, **kwargs)
        print("leave", func.__name__)  # type: ignore
        return result

    return wrapper


def async_traced(func: Callable[P, R]) -> Callable[P, R]:
    @functools.wraps(func)
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        print("await", func.__name__)  # type: ignore
        result = await func(*args, **kwargs)  # type: ignore
        print("awaited", func.__name__)  # type: ignore
        return result

    return wrapper  # type: ignore


@dataclass
class Account:
    owner: str
    balance: int

    @traced
    def deposit(self: inout[Self], amount: int) -> int:
        self.balance += amount
        return self.balance

    @traced
    def describe(self) -> str:
        return self.owner + ":" + str(self.balance)


@async_traced
async def fetch(key: str, delay: int = 1) -> str:
    await asyncio.sleep(0)
    return key * delay


@traced
def label(name: str) -> str:
    return "<" + name + ">"


async def main() -> None:
    account = Account("ann", 10)
    print(account.deposit(5))
    print(account.describe())
    print(await fetch("ab", delay=2))
    print(label("x"))


if __name__ == "__main__":
    asyncio.run(main())
