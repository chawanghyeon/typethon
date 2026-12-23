import asyncio
from collections.abc import AsyncGenerator


async def events(n: int) -> AsyncGenerator[list[int], None]:
    kept = [n] * 3
    try:
        yield [0]
    finally:
        await asyncio.sleep(0)
        print("last", kept)
        yield [n, n + 1]


async def failing(n: int) -> AsyncGenerator[str, None]:
    text = f"kept {n}"
    try:
        yield text
    finally:
        raise ValueError(text)


async def ignored() -> None:
    g = events(3)
    print(await anext(g))
    try:
        await g.aclose()
    except RuntimeError as e:
        print("ignored", e)


async def raised() -> None:
    g = failing(1)
    print(await anext(g))
    try:
        await g.aclose()
    except ValueError as e:
        print("raised", e)


async def main() -> None:
    await ignored()
    await raised()
    async for e in events(5):
        print(e)


if __name__ == "__main__":
    asyncio.run(main())
