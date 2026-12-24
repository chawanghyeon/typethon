import asyncio


async def work() -> None:
    await asyncio.sleep(0)


async def main() -> None:
    group = asyncio.TaskGroup()
    async with group as tg:
        tg.create_task(work())


if __name__ == "__main__":
    asyncio.run(main())
