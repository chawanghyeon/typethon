import asyncio
from collections.abc import AsyncIterator


async def items(name: str) -> AsyncIterator[str]:
    try:
        for i in range(3):
            await asyncio.sleep(0)
            yield name + str(i)
    finally:
        print("close", name)
        await asyncio.sleep(0)
        print("closed", name)


async def returns() -> str:
    async for a in items("a"):
        async for b in items("b"):
            async for c in items("c"):
                if c == "c1":
                    return a + b + c
    return ""


async def raises() -> str:
    async for a in items("a"):
        async for b in items("b"):
            if b == "b1":
                raise ValueError(a + b)
    return ""


async def turns(n: int) -> None:
    for i in range(n):
        print("turn", i)
        await asyncio.sleep(0)


async def run() -> None:
    print(await returns())
    await turns(5)
    try:
        print(await raises())
    except ValueError as e:
        print("caught", e)
    await turns(5)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
