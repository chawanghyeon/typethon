import asyncio
from collections.abc import AsyncGenerator
from contextlib import aclosing


async def ticker(name: str, n: int) -> AsyncGenerator[int, None]:
    try:
        for i in range(n):
            await asyncio.sleep(0)
            yield i
    finally:
        print(name, "cleanup")


async def slow_cleanup(name: str) -> AsyncGenerator[str, None]:
    try:
        yield name + "1"
        yield name + "2"
    finally:
        await asyncio.sleep(0)
        print(name, "awaited cleanup")


async def early() -> None:
    async for i in ticker("a", 5):
        if i == 1:
            break
    print("after break")


async def closed() -> None:
    async with aclosing(ticker("b", 5)) as g:
        async for i in g:
            if i == 1:
                break
    print("after aclosing")


async def explicit() -> None:
    g = ticker("c", 3)
    print(await anext(g))
    await g.aclose()
    print("closed")
    try:
        await anext(g)
    except StopAsyncIteration:
        print("stopped")
    await g.aclose()


async def untouched() -> None:
    g = ticker("never", 3)
    await g.aclose()
    print("untouched closed")


async def finished() -> None:
    async for i in ticker("done", 2):
        print("done item", i)
    print("after finished")


async def cleanup_waits() -> None:
    async with aclosing(slow_cleanup("s")) as g:
        print(await anext(g))
    print("after slow")


async def consume(name: str) -> None:
    async for i in ticker(name, 100):
        print(name, "got", i)
        await asyncio.sleep(10.0)


async def main() -> None:
    await early()
    print("one")
    await asyncio.sleep(0)
    print("two")
    await asyncio.sleep(0)
    print("three")
    await closed()
    await explicit()
    await untouched()
    await finished()
    await cleanup_waits()
    t = asyncio.create_task(consume("d"))
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    t.cancel()
    try:
        await t
    except asyncio.CancelledError:
        print("cancelled")
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    print("end")


if __name__ == "__main__":
    asyncio.run(main())
