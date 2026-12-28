import asyncio


async def fails(turns: int) -> None:
    for _ in range(turns):
        await asyncio.sleep(0)
    raise ValueError(f"after {turns}")


async def waits_at_exit() -> None:
    async with asyncio.timeout(0.05):
        try:
            async with asyncio.TaskGroup() as group:
                group.create_task(fails(1))
        except ExceptionGroup as found:
            print(found, len(found.exceptions))
        await asyncio.sleep(5)


async def waits_in_body() -> None:
    async with asyncio.timeout(0.05):
        try:
            async with asyncio.TaskGroup() as group:
                group.create_task(fails(1))
                await asyncio.sleep(5)
        except ExceptionGroup as found:
            print(found, len(found.exceptions))
        await asyncio.sleep(5)


async def run() -> None:
    try:
        await waits_in_body()
    except TimeoutError:
        print("body timed out")
    try:
        await waits_at_exit()
    except TimeoutError:
        print("exit timed out")
    except asyncio.CancelledError:
        print("exit cancelled")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
