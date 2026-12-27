import asyncio

import tinyaio


async def add_one(n: int) -> int:
    await asyncio.sleep(0)
    return n + 1


async def _hidden(n: int) -> int:
    m: int = await tinyaio.double(n)
    return m + 100


async def _fails(n: int) -> int:
    await asyncio.sleep(0)
    raise LookupError(f"none of {n}")


async def _main() -> None:
    a: int = await tinyaio.back(add_one, 5)
    b: int = await tinyaio.back(_hidden, 6)
    print(a, b)
    try:
        c: int = await tinyaio.back(_fails, 7)
        print(c)
    except LookupError as e:
        print("lookup", e)
    base = 1000

    async def near(n: int) -> int:
        await asyncio.sleep(0)
        return n + base

    d: int = await tinyaio.back(near, 1)
    print(d, tinyaio.told())


def main() -> None:
    asyncio.run(_main())
    n: int = tinyaio.run(add_one, 41)
    print(n)
