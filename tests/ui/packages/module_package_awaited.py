import asyncio

import tinyaio


async def limited() -> None:
    n: int = await asyncio.wait_for(tinyaio.double(2), 1.0)
    print(n)


async def together() -> None:
    ns = await asyncio.gather(tinyaio.double(2), tinyaio.double(3))
    print(ns)


async def started() -> None:
    t = asyncio.create_task(tinyaio.double(2))
    print(await t)


async def kept() -> None:
    c = tinyaio.double(2)
    n: int = await c
    print(n)


async def grouped() -> None:
    async with asyncio.TaskGroup() as g:
        g.create_task(tinyaio.double(2))


async def looped() -> None:
    async for n in tinyaio.numbers(3):
        print(n)
