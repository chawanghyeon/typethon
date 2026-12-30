import asyncio


async def fetch(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def total(xs: list[int]) -> int:
    await asyncio.sleep(0)
    return sum(xs)


def outside() -> int:
    return await fetch(1)


async def main() -> None:
    fetch(1)
    xs = [1, 2]
    task = asyncio.create_task(total(xs))
    print(await task)
    print(await 3)


if __name__ == "__main__":
    asyncio.run(main())
