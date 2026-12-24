import asyncio

from typethon import own


async def one() -> int:
    await asyncio.sleep(0)
    return 1


async def fail() -> None:
    await asyncio.sleep(0.01)
    raise ValueError("failed")


async def insists(tg: own[asyncio.TaskGroup]) -> None:
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError:
        try:
            tg.create_task(one())
        except RuntimeError as e:
            print(e)
        raise


async def main() -> None:
    async with asyncio.TaskGroup() as tg:
        first = tg.create_task(one())
    print(await first)
    try:
        tg.create_task(one())
    except RuntimeError as e:
        print(e)
    try:
        async with tg:
            print("never")
    except RuntimeError as e:
        print(e)
    try:
        async with asyncio.TaskGroup() as failing:
            failing.create_task(insists(failing))
            failing.create_task(fail())
    except ExceptionGroup as e:
        print(e)


if __name__ == "__main__":
    asyncio.run(main())
