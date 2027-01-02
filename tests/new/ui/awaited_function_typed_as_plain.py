import asyncio
from collections.abc import Callable
from typing import ParamSpec, TypeVar

from typethon import own

P = ParamSpec("P")
R = TypeVar("R")


def traced(func: own[Callable[P, R]]) -> Callable[P, R]:
    async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
        return await func(*args, **kwargs)

    return wrapper


@traced
async def fetch(key: str) -> str:
    await asyncio.sleep(0)
    return key


async def main() -> None:
    print(await fetch("a"))


if __name__ == "__main__":
    asyncio.run(main())
