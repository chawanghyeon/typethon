import asyncio
from dataclasses import dataclass
from typing import Self

from typethon import inout


@dataclass
class Item:
    name: str
    price: int


async def double(n: int) -> int:
    await asyncio.sleep(0)
    return n * 2


class Counter:
    def __init__(self, start: int) -> None:
        self.total: int = start

    async def add(self: inout[Self], n: int) -> int:
        await asyncio.sleep(0)
        self.total += n
        return self.total

    @staticmethod
    async def twice(n: int) -> int:
        return await double(n) + await double(n)

    @classmethod
    async def starting(cls, n: int) -> int:
        await asyncio.sleep(0)
        return cls(n).total


async def greet(name: str) -> str:
    await asyncio.sleep(0)
    return f"hello {name}"


async def words(text: str) -> list[str]:
    await asyncio.sleep(0)
    return text.split(" ")


async def make(name: str, price: int) -> Item:
    await asyncio.sleep(0)
    return Item(name, price)


async def nothing() -> None:
    await asyncio.sleep(0)


async def risky(n: int) -> int:
    await asyncio.sleep(0)
    if n > 1:
        raise ValueError(f"too big: {n}")
    return n


async def safe(n: int) -> str:
    try:
        return str(await risky(n))
    except ValueError as e:
        return f"caught {e}"


async def fib(n: int) -> int:
    if n < 2:
        return n
    return await fib(n - 1) + await fib(n - 2)


async def total(xs: list[int]) -> int:
    count = 0
    for x in xs:
        count += await double(x)
    return count


async def main() -> None:
    print(await double(21))
    print(await greet("typethon"))
    print(await words("a b c"))
    item = await make("pen", 3)
    print(item.name, item.price)
    await nothing()
    c = Counter(10)
    print(await c.add(5))
    print(await c.add(1))
    print(await Counter.twice(4))
    print(await Counter.starting(7))
    print(await safe(1))
    print(await safe(5))
    print(await fib(10))
    print(await total([1, 2, 3]))


if __name__ == "__main__":
    asyncio.run(main())
