import asyncio


class Journal:
    def __init__(self) -> None:
        self.text: str = ""

    async def grow(self, more: str) -> None:
        self.text += await fetched(more)


async def fetched(more: str) -> str:
    await asyncio.sleep(0)
    return more


JOURNAL = Journal()


async def add(more: str) -> None:
    await JOURNAL.grow(more)


async def main() -> None:
    first = asyncio.create_task(add("a"))
    second = asyncio.create_task(add("b"))
    await first
    await second
    print(JOURNAL.text)


if __name__ == "__main__":
    asyncio.run(main())
