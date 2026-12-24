import asyncio

tasks: list[asyncio.Task[int]] = []


async def ends() -> int:
    tasks[0].cancel()
    return 1


async def child() -> None:
    try:
        await asyncio.sleep(5)
    finally:
        print("child cleans up")


async def waits() -> int:
    held = asyncio.create_task(child())
    await asyncio.sleep(0)
    tasks[1].cancel()
    try:
        await held
    except asyncio.CancelledError:
        print("waiter sees it after the child", held.done())
        raise
    return 2


async def main() -> None:
    global tasks
    first = asyncio.create_task(ends())
    tasks.append(first)
    second = asyncio.create_task(waits())
    tasks.append(second)
    for _ in range(8):
        await asyncio.sleep(0)
    print(tasks[0].done(), tasks[0].cancelled())
    print(tasks[1].done(), tasks[1].cancelled())


if __name__ == "__main__":
    asyncio.run(main())
