import asyncio
from collections.abc import Iterator


def by_iter() -> None:
    n = 0
    it = iter(lambda: n, 5)
    print(next(it))
    n = 3
    print(next(it))


def by_generator(word: str) -> None:
    text = word

    def repeated() -> Iterator[str]:
        for _ in range(3):
            yield text

    for part in repeated():
        print(part)
        text += "!"


async def by_task() -> None:
    n = 0

    async def work() -> None:
        print(n)

    task = asyncio.create_task(work())
    n = 5
    await task


async def main() -> None:
    by_iter()
    by_generator("a")
    await by_task()


if __name__ == "__main__":
    asyncio.run(main())
