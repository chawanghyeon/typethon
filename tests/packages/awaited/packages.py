import asyncio

import tinyaio

TOTALS: list[int] = []


async def typed(n: int) -> int:
    a: int = await tinyaio.double(n)
    b: int = await tinyaio.soon(3)
    c: int = await tinyaio.Later(4)
    return a + b + c


async def chained() -> str:
    text: str = (await tinyaio.Client("c").get("/x", times=2)).text
    d: dict[str, str | int] = await (await tinyaio.Client("d").get("/y")).json()
    await tinyaio.Counting(2)
    return f"{text} {d}"


async def caught() -> str:
    try:
        await tinyaio.fails("oh")
    except ValueError as e:
        return f"caught {e}"
    return "no"


async def together() -> list[int]:
    return await asyncio.gather(*[typed(n) for n in range(3)])


async def limited() -> str:
    try:
        async with asyncio.timeout(0.005):
            await tinyaio.slow("limited")
    except TimeoutError:
        print("late")
    try:
        await asyncio.wait_for(_named("inner"), 0.005)
    except TimeoutError:
        print("late too")
    return "went on"


async def _named(name: str) -> str:
    s: str = await tinyaio.slow(name)
    return s


async def stays() -> str:
    s: str = await tinyaio.stubborn()
    return s


async def not_awaitable() -> None:
    await tinyaio.told()


def _add(n: int) -> int:
    global TOTALS
    TOTALS.append(n)
    return sum(TOTALS)


async def called_back() -> int:
    a: int = await tinyaio.calls(_add, 5)
    b: int = await tinyaio.calls(_add, 6)
    return a + b


async def cancels() -> str:
    t = asyncio.create_task(_named("task"))
    await asyncio.sleep(0.001)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        return "cancelled"
    return "no"


async def _main() -> None:
    print(await typed(1), tinyaio.told())
    print(await chained())
    print(await caught(), tinyaio.told())
    print(await together(), tinyaio.told())
    print(await limited(), tinyaio.told())
    print(await called_back())
    print(await cancels(), tinyaio.told())


def main() -> None:
    asyncio.run(_main())
