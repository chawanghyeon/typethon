import asyncio


async def late() -> None:
    print("late starts")
    await asyncio.sleep(0.05)
    print("late")


async def worker() -> None:
    try:
        await asyncio.sleep(10)
    finally:
        print("worker cleans up")
        asyncio.create_task(late())  # noqa: RUF006


async def last() -> None:
    print("last starts")
    await asyncio.sleep(1)
    print("last")


async def main() -> None:
    task = asyncio.create_task(worker())
    await asyncio.sleep(0)
    print("main ends", task.done())
    asyncio.create_task(last())  # noqa: RUF006


if __name__ == "__main__":
    asyncio.run(main())
