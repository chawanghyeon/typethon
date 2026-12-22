import asyncio
from collections.abc import AsyncIterator


async def squares(n: int) -> AsyncIterator[int]:
    for i in range(n):
        await asyncio.sleep(0)
        yield i * i


async def names(n: int) -> AsyncIterator[str]:
    for i in range(n):
        yield "n" + str(i)


async def double(x: int) -> int:
    await asyncio.sleep(0)
    return x * 2


async def listed() -> list[int]:
    return [x async for x in squares(5) if x != 4]


async def main() -> None:
    values = [x + 1 async for x in squares(4)]
    print(values)
    print(await listed())
    unique = {x % 3 async for x in squares(6)}
    print(sorted(unique))
    table = {n: len(n) async for n in names(3)}
    print(table)
    texts = [n + "!" async for n in names(2)]
    print(texts)
    doubled = [await double(x) for x in [1, 2, 3]]
    print(doubled)
    both = [await double(x) async for x in squares(3)]
    print(both)
    print(len([x async for x in squares(3)]))
    print("-".join([n async for n in names(2)]))


if __name__ == "__main__":
    asyncio.run(main())
