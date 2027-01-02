import asyncio


async def main() -> None:
    task = asyncio.create_task(asyncio.sleep(1))
    await asyncio.shield(task)
    await asyncio.wait([task])
    await asyncio.to_thread(print, 1)


if __name__ == "__main__":
    asyncio.run(main())
