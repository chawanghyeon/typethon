import asyncio


async def slow(name: str) -> None:
    try:
        await asyncio.sleep(1)
        print(name, "never")
    finally:
        print(name, "cleans up")


async def main() -> None:
    try:
        async with asyncio.timeout(0.02):
            await slow("a")
    except TimeoutError:
        print("timed out")
    async with asyncio.timeout(1):
        await asyncio.sleep(0.01)
        print("in time")
    async with asyncio.timeout(None):
        await asyncio.sleep(0)
        print("no limit")
    try:
        async with asyncio.timeout(1):
            async with asyncio.timeout(0.02):
                await slow("b")
    except TimeoutError:
        print("inner timed out")
    try:
        async with asyncio.timeout(0.02):
            async with asyncio.timeout(1):
                await slow("c")
    except TimeoutError:
        print("outer timed out")
    try:
        async with asyncio.timeout(1):
            raise ValueError("inside")
    except ValueError as e:
        print("passes", e)


if __name__ == "__main__":
    asyncio.run(main())
