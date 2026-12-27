import asyncio
from collections.abc import Iterator


async def by_task() -> None:
    n = 0

    async def work() -> int:
        await asyncio.sleep(0)
        if n < 2:
            raise ValueError(f"no {n}")
        return n * 10

    while True:
        task = asyncio.create_task(work())
        try:
            print(await task)
            break
        except ValueError as e:
            print(e)
            n += 1
    n = 7
    print(n)


async def by_call() -> None:
    n = 0

    async def work() -> int:
        await asyncio.sleep(float(n))
        return n

    for seconds in [5, 0]:
        n = seconds
        try:
            print(await asyncio.wait_for(work(), 0.01))
        except TimeoutError:
            n = 3
            print("late", n)


async def by_limit() -> None:
    n = 1

    async def work() -> int:
        await asyncio.sleep(float(n))
        return n

    async def rest() -> None:
        await asyncio.sleep(0)

    working = asyncio.create_task(work())
    try:
        resting = asyncio.create_task(rest())
        print(await asyncio.wait_for(working, 0.01))
        await resting
    except TimeoutError:
        n = 3
        print("stopped", n)


async def by_gather() -> None:
    n = 1

    async def work(by: int) -> int:
        await asyncio.sleep(0)
        return n * by

    print(await asyncio.gather(work(1), work(2)))
    n = 2
    print(await asyncio.gather(work(1), work(2)))


def by_generator() -> None:
    n = 1

    def counted() -> Iterator[int]:
        for i in range(3):
            if i == 2:
                raise ValueError("ended")
            yield n + i

    try:
        for part in counted():
            print(part)
    except ValueError as e:
        n = 10
        print(e, n)


async def main() -> None:
    await by_task()
    await by_call()
    await by_limit()
    await by_gather()
    by_generator()


if __name__ == "__main__":
    asyncio.run(main())
