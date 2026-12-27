import asyncio


async def label(n: int) -> str:
    await asyncio.sleep(0)
    return f"label {n} " * 5


async def pair(n: int) -> tuple[str, int]:
    await asyncio.sleep(0)
    return f"pair {n} " * 5, n


async def maybe(n: int) -> str | None:
    await asyncio.sleep(0)
    return f"maybe {n} " * 5 if n else None


async def size(tasks: list[asyncio.Task[str]]) -> int:
    names = await asyncio.gather(*tasks)
    return sum(len(name) for name in names)


async def main() -> None:
    labels = [asyncio.create_task(label(n)) for n in range(3)]
    print(await size(labels))
    print(await asyncio.gather(*labels))
    filler = [f"filler {n} " * 5 for n in range(20)]
    print(labels[0].result(), await labels[1], len(filler))
    pairs = [asyncio.create_task(pair(n)) for n in range(2)]
    print(await asyncio.gather(*pairs))
    print(await pairs[1], pairs[0].result())
    some = [asyncio.create_task(maybe(n)) for n in range(2)]
    print(await some[1])
    print(await asyncio.gather(*some), await some[0])


if __name__ == "__main__":
    asyncio.run(main())
