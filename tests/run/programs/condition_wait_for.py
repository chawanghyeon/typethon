import asyncio

BOXES: list[int] = []
CHANGED = asyncio.Condition()


async def add(n: int, wait: float) -> None:
    global BOXES
    await asyncio.sleep(wait)
    async with CHANGED:
        BOXES.append(n)
        CHANGED.notify_all()


async def main() -> None:
    async with asyncio.TaskGroup() as group:
        group.create_task(add(1, 0.0))
        group.create_task(add(2, 0.01))
        async with CHANGED:
            await CHANGED.wait_for(lambda: len(BOXES) == 2)
        print(BOXES)


if __name__ == "__main__":
    asyncio.run(main())
