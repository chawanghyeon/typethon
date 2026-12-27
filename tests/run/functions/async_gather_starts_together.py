import asyncio
from collections.abc import Awaitable, Callable

from typethon import own


async def price(n: int) -> int:
    print("price", n)
    await asyncio.sleep(0)
    await asyncio.sleep(0)
    print("priced", n)
    return n * 10


async def work(names: own[list[str]], cost: int) -> int:
    print("work", names, cost)
    await asyncio.sleep(0)
    print("work ends", names)
    return len(names) + cost


def checked(n: int) -> int:
    if n > 2:
        raise ValueError(f"no {n}")
    return n


async def turns() -> None:
    for _ in range(4):
        await asyncio.sleep(0)


async def awaited() -> None:
    a, b = await asyncio.gather(work(["a"], await price(1)), work(["b"], await price(2)))
    print(a, b)
    print(await asyncio.gather(*[work([str(n)], await price(n)) for n in range(3, 6)]))


async def refused() -> None:
    try:
        a, b = await asyncio.gather(work(["x"], checked(1)), work(["y"], checked(3)))
        print(a, b)
    except ValueError as e:
        print("written", e)
    await turns()
    try:
        print(await asyncio.gather(*[work([str(n)], checked(n)) for n in range(1, 5)]))
    except ValueError as e:
        print("listed", e)
    await turns()


async def through(make: own[Callable[[int], Awaitable[int]]]) -> None:
    print(await asyncio.gather(make(1), make(2)))
    try:
        print(await asyncio.gather(make(checked(2)), make(checked(4))))
    except ValueError as e:
        print("through", e)
    await turns()


async def stopped() -> None:
    waiting = asyncio.create_task(awaited())
    for _ in range(3):
        await asyncio.sleep(0)
    waiting.cancel()
    try:
        await waiting
    except asyncio.CancelledError:
        print("stopped")
    await turns()


async def main() -> None:
    await awaited()
    await refused()
    await through(price)
    await stopped()


if __name__ == "__main__":
    asyncio.run(main())
