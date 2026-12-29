import asyncio


async def quiet(name: str) -> None:
    await asyncio.sleep(0)
    print(name)


async def listed(n: int) -> list[int]:
    return [n, n + 1]


async def both() -> None:
    _, found = await asyncio.gather(quiet("a"), listed(2))
    print(found)
    text, nothing, more = await asyncio.gather(named(), quiet("b"), listed(5))
    print(text, nothing, more)


async def named() -> str:
    return "named"


def main() -> None:
    asyncio.run(both())


if __name__ == "__main__":
    main()
