import asyncio
import sys


async def doubled(n: int) -> int:
    await asyncio.sleep(0)
    return n * 2


async def total(items: list[int]) -> int:
    found = await asyncio.gather(*[doubled(i) for i in items])
    return sum(found)


async def names(count: int) -> list[str]:
    await asyncio.sleep(0)
    return [f"name {i}" for i in range(count)]


async def failing(text: str) -> None:
    await asyncio.sleep(0)
    raise ValueError(text)


def main(argv: list[str]) -> int:
    items = [1, 2, len(argv)]
    print(asyncio.run(total(items)))
    items.append(4)
    print(asyncio.run(total(items)), items)
    for name in asyncio.run(names(3)):
        print(name)
    try:
        asyncio.run(failing("gone"))
    except ValueError as err:
        print("caught", err)
    return 0


if __name__ == "__main__":
    try:
        code = main(sys.argv[1:])
    except OSError:
        code = 2
    asyncio.run(failing("last")) if code else print("done")
    sys.exit(code)
