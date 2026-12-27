import asyncio
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager


class Meter:
    def __init__(self) -> None:
        self.seen: int = 5


TOTAL = 1
METER = Meter()
LOG: list[int] = []


async def adding(n: int) -> AsyncIterator[int]:
    global TOTAL
    for i in range(n):
        await asyncio.sleep(0)
        TOTAL += 100
        yield i


async def seeing(n: int) -> AsyncIterator[int]:
    global METER
    for i in range(n):
        METER.seen += 1
        yield i


@asynccontextmanager
async def counted() -> AsyncGenerator[None, None]:
    global TOTAL
    TOTAL += 1000
    yield


async def entering(n: int) -> AsyncIterator[int]:
    for i in range(n):
        async with counted():
            await asyncio.sleep(0)
        yield i


async def noting(n: int) -> AsyncIterator[int]:
    global LOG
    for i in range(n):
        LOG.append(i)
        yield i


async def summed() -> int:
    return TOTAL + sum([i async for i in adding(3)])


async def listed() -> list[int]:
    return [TOTAL, len([i async for i in adding(2)]), TOTAL]


async def main() -> None:
    print(await summed(), TOTAL)
    print(await listed(), TOTAL)
    print(METER.seen + sum([i async for i in seeing(3)]), METER.seen)
    print(TOTAL + len([i async for i in entering(2)]), TOTAL)
    print(LOG, [i async for i in noting(2)])


if __name__ == "__main__":
    asyncio.run(main())
