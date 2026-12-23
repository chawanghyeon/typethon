import asyncio


async def slow(name: str, seconds: float) -> str:
    try:
        await asyncio.sleep(seconds)
    except asyncio.CancelledError:
        print(name, "cancelled")
        raise
    return name


async def stubborn() -> str:
    try:
        await asyncio.sleep(5)
    except asyncio.CancelledError:
        await asyncio.sleep(0)
    return "kept"


async def main() -> None:
    quick = asyncio.create_task(slow("quick", 0.0))
    print(await asyncio.wait_for(quick, 5))

    late = asyncio.create_task(slow("late", 5.0))
    try:
        await asyncio.wait_for(late, timeout=0.01)
    except TimeoutError:
        print("timed out", late.done(), late.cancelled())

    ended = asyncio.create_task(slow("ended", 0.0))
    while not ended.done():
        await asyncio.sleep(0)
    print(await asyncio.wait_for(ended, 0))

    now = asyncio.create_task(slow("now", 5.0))
    await asyncio.sleep(0)
    try:
        await asyncio.wait_for(now, 0)
    except TimeoutError:
        print("no time", now.done(), now.cancelled())

    keeps = asyncio.create_task(stubborn())
    print(await asyncio.wait_for(keeps, 0.01))


if __name__ == "__main__":
    asyncio.run(main())
