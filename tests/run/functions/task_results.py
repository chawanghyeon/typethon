import asyncio


async def work(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def named(n: int) -> str:
    await asyncio.sleep(0)
    return f"task {n}"


async def listed(n: int) -> list[int]:
    await asyncio.sleep(0)
    return [n] * n


async def quiet() -> None:
    await asyncio.sleep(0)


async def broken() -> int:
    raise ValueError("broken")


async def main() -> None:
    async with asyncio.TaskGroup() as tg:
        tasks = [tg.create_task(work(n)) for n in range(4)]
        name = tg.create_task(named(1))
        items = tg.create_task(listed(2))
        nothing = tg.create_task(quiet())
    print([t.result() for t in tasks], sum(t.result() for t in tasks))
    print(name.result(), name.result(), await name, await name, name.exception())
    print(items.result())
    nothing.result()
    failed = asyncio.create_task(broken())
    try:
        failed.result()
    except Exception as e:
        print(e)
    await asyncio.sleep(0)
    print(repr(failed.exception()), failed.done())
    try:
        failed.result()
    except ValueError as e:
        print("result", e)
    slow = asyncio.create_task(asyncio_sleep())
    slow.cancel()
    await asyncio.sleep(0)
    try:
        slow.result()
    except asyncio.CancelledError:
        print("cancelled", slow.cancelled())


async def asyncio_sleep() -> None:
    await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())
