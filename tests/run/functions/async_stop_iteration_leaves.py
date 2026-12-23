import asyncio
from collections.abc import AsyncIterator, Iterator


async def count(n: int) -> AsyncIterator[int]:
    for i in range(n):
        yield i


async def doubled(n: int) -> AsyncIterator[int]:
    it = count(n)
    while True:
        x = await anext(it)
        yield x * 2


def items(xs: list[int]) -> Iterator[int]:
    yield from xs


async def first(xs: list[int]) -> int:
    it = items(xs)
    return next(it)


async def stops(n: int) -> AsyncIterator[int]:
    yield n
    raise StopIteration


async def main() -> None:
    try:
        async for v in doubled(2):
            print(v)
        print("ended")
    except RuntimeError as e:
        print("runtime", e)
    print(await first([7]))
    try:
        print(await first([]))
    except StopIteration:
        print("stopped")
    except RuntimeError as e:
        print("runtime", e)
    try:
        async for v in stops(5):
            print(v)
    except RuntimeError as e:
        print("runtime", e)


if __name__ == "__main__":
    asyncio.run(main())
