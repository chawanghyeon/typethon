import asyncio

ITEMS: list[list[int]] = [[1, 2, 3], [4]]


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        global ITEMS
        ITEMS.clear()


async def make(fails: bool) -> Guard:
    if fails:
        raise ValueError("no guard")
    return Guard("result")


async def pause() -> None:
    await asyncio.sleep(0)


async def cleared() -> None:
    tasks = [asyncio.create_task(make(False))]
    await asyncio.sleep(0)
    first = ITEMS[0]
    tasks.clear()
    print(first)


async def replaced() -> None:
    tasks = {"a": asyncio.create_task(make(False))}
    await asyncio.sleep(0)
    first = ITEMS[0]
    del tasks["a"]
    print(first)


async def started() -> None:
    asyncio.create_task(make(False))
    await asyncio.sleep(0)
    first = ITEMS[0]
    other = asyncio.create_task(pause())
    print(first)
    await other


async def gathered() -> None:
    first = ITEMS[0]
    try:
        await asyncio.gather(make(False), make(True))
    except ValueError as e:
        print(e)
    print(first)


async def grouped() -> None:
    async with asyncio.TaskGroup() as tg:
        tg.create_task(make(False))
    first = ITEMS[0]
    del tg
    print(first)


async def run() -> None:
    await cleared()
    await replaced()
    await started()
    await gathered()
    await grouped()


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
