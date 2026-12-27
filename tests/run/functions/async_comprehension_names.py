import asyncio
from collections.abc import AsyncIterator


async def count(n: int) -> AsyncIterator[int]:
    for i in range(n):
        await asyncio.sleep(0)
        yield i


async def words() -> AsyncIterator[str]:
    for word in ("ab", "c"):
        await asyncio.sleep(0)
        yield word


async def kept_outside() -> None:
    n = 4
    squares = [n * n async for n in count(n)]
    print(n, squares)
    total = 7
    odd = {total async for total in count(5) if total % 2}
    print(total, sorted(odd))
    key, value = "k", 1
    table = {key: value async for key in words() for value in range(2) if value}
    print(key, value, table)


async def two_types() -> None:
    found = [x + 1 async for x in count(3)]
    texts = [x.upper() async for x in words()]
    sizes = {x: len(x) async for x in words()}
    rows = [[x * y for x in range(2)] async for y in count(3)]
    print(found, texts, sizes, rows)


async def returned(n: int) -> list[int]:
    return [n async for n in count(n) if n > 1]


def plain(n: int) -> int:
    total = 0
    for square in (n * n for n in range(n)):
        total += square
    return total + n


async def main() -> None:
    await kept_outside()
    await two_types()
    print(await returned(4), plain(4))


if __name__ == "__main__":
    asyncio.run(main())
