import asyncio
from collections.abc import AsyncGenerator, AsyncIterator


async def slow() -> AsyncIterator[int]:
    try:
        await asyncio.sleep(0.05)
        yield 1
    finally:
        print("closed")


async def closes_slowly() -> AsyncGenerator[int, None]:
    try:
        yield 1
    finally:
        try:
            await asyncio.sleep(1)
        finally:
            print("close stopped")


async def part(name: str) -> None:
    try:
        await asyncio.sleep(1)
    finally:
        print(name, "cleans up")


async def main() -> None:
    it = slow()
    try:
        print(await asyncio.wait_for(anext(it), 0.01))
    except TimeoutError:
        print("item timed out")
    try:
        print(await anext(it))
    except StopAsyncIteration:
        print("ended")
    try:
        await asyncio.wait_for(asyncio.gather(part("a"), part("b")), 0.01)
    except TimeoutError:
        print("gather timed out")
    other = closes_slowly()
    print(await anext(other))
    try:
        await asyncio.wait_for(other.aclose(), 0.01)
    except TimeoutError:
        print("close timed out")
    try:
        await asyncio.wait_for(asyncio.sleep(1), 0.01)
    except TimeoutError:
        print("sleep timed out")


if __name__ == "__main__":
    asyncio.run(main())
