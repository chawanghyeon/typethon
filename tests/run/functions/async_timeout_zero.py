import asyncio


async def x() -> None:
    print("x")


async def main() -> None:
    async with asyncio.timeout(0):
        task = asyncio.create_task(x())
    await asyncio.sleep(0)
    print("main", task.done())
    try:
        async with asyncio.timeout(0):
            await asyncio.sleep(0)
            print("never")
    except TimeoutError:
        print("no time")


if __name__ == "__main__":
    asyncio.run(main())
