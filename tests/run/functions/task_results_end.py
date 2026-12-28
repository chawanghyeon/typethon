import asyncio

ENDED: list[str] = []


class Guard:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def __del__(self) -> None:
        global ENDED
        ENDED.append(self.name)


async def make(name: str) -> Guard:
    return Guard(name)


async def run() -> None:
    tasks = [asyncio.create_task(make("a"))]
    for _ in range(3):
        await asyncio.sleep(0)
    before = len(ENDED)
    tasks.clear()
    print(before, ENDED)
    kept = await asyncio.create_task(make("c"))
    print(kept.name, ENDED)


def main() -> None:
    asyncio.run(run())
    print(ENDED)


if __name__ == "__main__":
    main()
