import asyncio
from collections.abc import Iterator


def risky(n: int) -> int:
    if n > 0:
        raise ValueError("no")
    return n


def by_generator() -> None:
    n = 1

    def counted() -> Iterator[int]:
        for i in range(2):
            yield n + i

    it = counted()
    try:
        print(risky(n))
    except ValueError as e:
        print(e)
        n = 10
    print(list(it))


async def by_task() -> None:
    n = 1

    async def work() -> None:
        await asyncio.sleep(0)
        print(n)

    task = asyncio.create_task(work())
    try:
        print(risky(n))
    except ValueError:
        n = 10
    await task


async def by_gather() -> None:
    n = 1

    async def slow() -> None:
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        print(n)

    async def fails() -> None:
        print(risky(1))

    try:
        await asyncio.gather(slow(), fails())
    except ValueError:
        n = 10
    await asyncio.sleep(0.01)
    print(n)


async def by_one_of_two(first: bool) -> None:
    n = 1

    async def show() -> None:
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        print(n)

    async def rest() -> None:
        await asyncio.sleep(0)

    shown = asyncio.create_task(show())
    resting = asyncio.create_task(rest())
    chosen = shown if first else resting
    await chosen
    n = 10
    await asyncio.sleep(0.01)
    print(n)


async def main() -> None:
    by_generator()
    await by_task()
    await by_gather()
    await by_one_of_two(False)


if __name__ == "__main__":
    asyncio.run(main())
