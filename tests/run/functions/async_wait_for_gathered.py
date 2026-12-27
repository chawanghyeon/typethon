import asyncio


async def number(n: int) -> int:
    await asyncio.sleep(0)
    return n


async def text(n: int) -> str:
    await asyncio.sleep(0)
    return f"text {n}"


async def nothing() -> None:
    await asyncio.sleep(0)


async def main() -> None:
    print(await asyncio.wait_for(asyncio.gather(number(2), number(3)), 5))
    n, words = await asyncio.wait_for(asyncio.gather(number(4), text(5)), timeout=5)
    print(n, words)
    found = await asyncio.wait_for(asyncio.gather(*[text(i) for i in range(3)]), 5)
    found.append("more")
    print(found)
    tasks = [asyncio.create_task(number(i)) for i in range(3)]
    print(sum(await asyncio.wait_for(asyncio.gather(*tasks), 5)))
    await asyncio.wait_for(asyncio.gather(nothing(), nothing()), 5)
    await asyncio.wait_for(asyncio.gather(number(6), text(7)), 5)


if __name__ == "__main__":
    asyncio.run(main())
