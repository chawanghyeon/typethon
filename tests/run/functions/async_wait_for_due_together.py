import asyncio
import time


async def quick(name: str) -> str:
    await asyncio.sleep(0.01)
    return name + " done"


async def two_waits(name: str) -> str:
    await asyncio.sleep(0.01)
    print(name, "waits again")
    await asyncio.sleep(0.01)
    return name + " done"


async def coroutine_limited(again: bool) -> str:
    try:
        if again:
            return await asyncio.wait_for(two_waits("second"), 0.03)
        return await asyncio.wait_for(quick("coroutine"), 0.03)
    except TimeoutError:
        return "coroutine late"


async def task_limited() -> str:
    job = asyncio.create_task(quick("task"))
    try:
        return await asyncio.wait_for(job, 0.03)
    except TimeoutError:
        return "task late"


async def held_up() -> None:
    for _ in range(4):
        await asyncio.sleep(0)
    time.sleep(0.06)


async def run() -> None:
    for again in (False, True):
        limited = asyncio.create_task(coroutine_limited(again))
        await held_up()
        print(await limited)
    joined = asyncio.create_task(task_limited())
    await held_up()
    print(await joined)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
