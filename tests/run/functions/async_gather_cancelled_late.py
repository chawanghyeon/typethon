import asyncio


async def child(n: int) -> int:
    await asyncio.sleep(0)
    print("child", n, "ends")
    return n


async def parent(count: int) -> None:
    numbers = list(range(count))
    try:
        print(await asyncio.gather(*[child(n) for n in numbers]))
    except asyncio.CancelledError:
        print("parent cancelled")
        raise


async def run() -> None:
    for count in (1, 2):
        task = asyncio.create_task(parent(count))
        for _ in range(3):
            await asyncio.sleep(0)
        print("cancel", task.cancel())
        for turn in range(3):
            await asyncio.sleep(0)
            print("turn", turn, task.done())
        print(task.cancelled())


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
