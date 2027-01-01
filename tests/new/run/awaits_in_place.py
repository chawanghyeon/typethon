import asyncio
from collections.abc import AsyncIterator

T: list[int] = []


async def value(n: int) -> str:
    global T
    await asyncio.sleep(0)
    T.append(n)
    return f"v{n}"


async def agen(n: int) -> AsyncIterator[str]:
    for i in range(n):
        await asyncio.sleep(0)
        t = asyncio.create_task(value(i))
        x = await t
        yield x + "!"


async def stuck() -> None:
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError:
        print("cancelled")
        raise
    finally:
        await asyncio.sleep(0)
        print("left")


async def main() -> None:
    t = asyncio.create_task(value(1))
    print(await t, await t)
    s = asyncio.create_task(stuck())
    await asyncio.sleep(0.01)
    s.cancel()
    try:
        await s
    except asyncio.CancelledError:
        print("seen")
    async for x in agen(3):
        print(x)
    await asyncio.sleep(0, "r")
    print(await asyncio.sleep(0, "r"))
    a, b = await asyncio.gather(value(5), value(6))
    print(a, b, T)
    print(sum([len(v) for v in await asyncio.gather(*[value(i) for i in range(4)])]))


if __name__ == "__main__":
    asyncio.run(main())
