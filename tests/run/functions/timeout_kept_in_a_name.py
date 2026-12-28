import asyncio


async def slow(name: str, seconds: float, bad: bool) -> str:
    try:
        await asyncio.sleep(5)
    finally:
        await asyncio.sleep(seconds)
        print(name, "clean")
        if bad:
            raise ValueError(name * 3)
    return name


async def team(name: str, seconds: float, bad: bool) -> list[str]:
    async with asyncio.TaskGroup() as group:
        one = group.create_task(slow(name + "1", seconds, False))
        two = group.create_task(slow(name + "2", seconds + 0.02, bad))
    return [one.result(), two.result()]


async def teams(bad: bool) -> None:
    limit = asyncio.timeout(0.02)
    try:
        async with limit:
            a, b = await asyncio.gather(team("a", 0.02, bad), team("b", 0.07, False))
            print("never", a, b)
    except TimeoutError:
        print("late", limit.expired())
    except ExceptionGroup as e:
        print(e.message, [str(x) for x in e.exceptions], limit.expired())
    await asyncio.sleep(0.1)


async def limited(seconds: float) -> str:
    limit = asyncio.timeout(seconds)
    try:
        async with limit:
            await asyncio.sleep(0.02)
    except TimeoutError:
        return f"late {limit.expired()}"
    return f"in time {limit.expired()}"


async def run() -> None:
    print(await limited(0.001), await limited(5.0))
    await teams(False)
    await teams(True)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
