import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager


@asynccontextmanager
async def sized(n: int) -> AsyncGenerator[int, None]:
    size = n + 1
    await asyncio.sleep(0)
    yield size
    size += 100
    print("manager ends with", size)


@asynccontextmanager
async def opened(name: str) -> AsyncGenerator[str, None]:
    label = "opened " + name
    if name == "bad":
        raise ValueError(label)
    yield label
    print("closed", label)


@asynccontextmanager
async def between(low: int, high: int) -> AsyncGenerator[int, None]:
    low += 1
    yield low
    print("between", low, high)


@asynccontextmanager
async def listed(n: int) -> AsyncGenerator[list[int], None]:
    found = [n]
    found.append(n + 1)
    try:
        yield found
    finally:
        print("listed", found)


async def main() -> None:
    async with sized(1) as got:
        print("inside", got)
    print("after", got)
    text = "old"
    try:
        async with opened("bad") as text:
            print("never", text)
    except ValueError as e:
        print("error", e)
    print("after the error", text)
    async with opened("good") as text:
        print("inside", text)
    print("after", text)
    low = 5
    async with between(1, low) as low:
        print("inside", low)
    print("after", low)
    async with listed(1) as xs:
        xs.append(7)
    async with listed(4) as xs:
        xs.append(8)
        print("inside", xs)


if __name__ == "__main__":
    asyncio.run(main())
