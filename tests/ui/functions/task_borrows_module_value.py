import asyncio

from typethon import inout

OUT: list[list[int]] = [[1]]


async def hold(out: inout[list[list[int]]]) -> None:
    first = out[0]
    await asyncio.sleep(0)
    print(first)


async def loop(out: list[list[int]]) -> None:
    for row in out:
        await asyncio.sleep(0)
        print(row)


async def main() -> None:
    global OUT
    task = asyncio.create_task(hold(OUT))
    other = asyncio.create_task(loop(OUT))
    await asyncio.sleep(0)
    OUT = [[2]]
    await task
    await other


async def shadowed() -> None:
    OUT: list[list[int]] = [[1]]
    task = asyncio.create_task(hold(OUT))
    await task


if __name__ == "__main__":
    asyncio.run(main())
