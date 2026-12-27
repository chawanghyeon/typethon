import asyncio
from collections.abc import AsyncIterator

from typethon import inout


async def later(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def changed(xs: inout[list[int]]) -> None:
    await asyncio.sleep(0)
    xs.append(1)


async def numbers(n: int) -> AsyncIterator[int]:
    for i in range(n):
        await asyncio.sleep(0)
        yield i
